import onnx, numpy as np, base64, json, re, gc, os
from onnx import numpy_helper as nh
from ctranslate2.specs import whisper_spec
from ctranslate2.converters.transformers import _WHISPER_ALIGNMENT_HEADS as AH
D='sherpa-onnx-whisper-small/'
def load(p):
    m=onnx.load(D+p); I={i.name:nh.to_array(i) for i in m.graph.initializer}; seq=[]
    prod={o:n for n in m.graph.node for o in n.output}
    for n in m.graph.node:
        if n.op_type=='MatMul' and n.input[1] in I: seq.append([n.name,I[n.input[1]].T.copy(),None,n.output[0]])
    # bias: the Add that consumes the MatMul output
    out={s[3]:s for s in seq}
    for n in m.graph.node:
        if n.op_type=='Add':
            for a,b in ((0,1),(1,0)):
                if n.input[a] in out and n.input[b] in I and I[n.input[b]].ndim==1: out[n.input[a]][2]=I[n.input[b]].copy()
    conv=[(n.name,[x for x in n.input]) for n in m.graph.node if n.op_type=='Conv']
    return I,seq,conv
def ln(s,I,k): s.gamma=I[k+'.weight'].copy(); s.beta=I[k+'.bias'].copy()
def lin(s,w,b): s.weight=w; 
def fuse(s,parts):
    s.weight=np.concatenate([p[1] for p in parts]); s.bias=np.concatenate([p[2] if p[2] is not None else np.zeros(p[1].shape[0],np.float32) for p in parts])
spec=whisper_spec.WhisperSpec(12,12,12,12)
I,seq,conv=load('small-encoder.onnx'); P='audioEncoder.'
print('enc matmuls',len(seq),[ (s[0].split('/')[-3:],s[2] is not None) for s in seq[:6]], conv)
cross=[s for s in seq if 'audioEncoder' not in s[0]]; print([(c[0],c[2] is not None) for c in cross[:6]]); seq=[s for s in seq if 'audioEncoder' in s[0]]; assert len(seq)==72 and len(cross)==24,(len(seq),len(cross))
ck_=[c for c in cross if c[2] is None]; cv_=[c for c in cross if c[2] is not None]; assert len(ck_)==12==len(cv_)
for c,s in zip(conv,(spec.encoder.conv1,spec.encoder.conv2)): s.weight=I[c[1][1]].copy(); s.bias=I[c[1][2]].copy()
spec.encoder.position_encodings.encodings=I[P+'positional_embedding'].copy(); ln(spec.encoder.layer_norm,I,P+'ln_post')
for i in range(12):
    L=spec.encoder.layer[i]; q,k,v,o,a,b=seq[i*6:i*6+6]; assert f'blocks.{i}/attn/query' in q[0] and 'mlp.2' in b[0]
    fuse(L.self_attention.linear[0],[q,k,v]); fuse(L.self_attention.linear[1],[o]); ln(L.self_attention.layer_norm,I,f'{P}blocks.{i}.attn_ln')
    fuse(L.ffn.linear_0,[a]); fuse(L.ffn.linear_1,[b]); ln(L.ffn.layer_norm,I,f'{P}blocks.{i}.mlp_ln')
del I,seq; gc.collect()
I,seq,_=load('small-decoder.onnx'); P='textDecoder.'
seq=[s for s in seq if max(s[1].shape)<=3072]; print('dec matmuls',len(seq),[s[0] for s in seq[:12]]); 
n=len(seq)//12; assert len(seq)==96,len(seq)
E=I[P+'token_embedding.weight'].copy(); spec.decoder.embeddings.weight=E; spec.decoder.projection.weight=E
spec.decoder.position_encodings.encodings=I[P+'positional_embedding'].copy(); ln(spec.decoder.layer_norm,I,P+'ln')
for i in range(12):
    L=spec.decoder.layer[i]; q,k,v,o,cq,co,a,b=seq[i*8:i*8+8]; ck,cv=ck_[i],cv_[i]; B=f'{P}blocks.{i}.'
    assert a[1].shape==(3072,768) and b[1].shape==(768,3072) and k[2] is None and q[2] is not None and ck[2] is None
    fuse(L.self_attention.linear[0],[q,k,v]); fuse(L.self_attention.linear[1],[o]); ln(L.self_attention.layer_norm,I,B+'attn_ln')
    fuse(L.attention.linear[0],[cq]); fuse(L.attention.linear[1],[ck,cv]); fuse(L.attention.linear[2],[co]); ln(L.attention.layer_norm,I,B+'cross_attn_ln')
    fuse(L.ffn.linear_0,[a]); fuse(L.ffn.linear_1,[b]); ln(L.ffn.layer_norm,I,B+'mlp_ln')
del I,seq; gc.collect()
# tokenizer
rank={}
for l in open(D+'small-tokens.txt'):
    t,i=l.split(); 
    if int(i)<50257: rank[base64.b64decode(t)]=int(i)
print('base tokens',len(rank))
bs=list(range(33,127))+list(range(161,173))+list(range(174,256)); cs=bs[:]; k=0
for b in range(256):
    if b not in bs: bs.append(b); cs.append(256+k); k+=1
b2u={b:chr(c) for b,c in zip(bs,cs)}; u=lambda b:''.join(b2u[x] for x in b)
def bpe(tok,mx):
    p=[bytes([x]) for x in tok]
    while True:
        best=None
        for j in range(len(p)-1):
            r=rank.get(p[j]+p[j+1])
            if r is not None and (best is None or r<best[0]): best=(r,j)
        if best is None or best[0]>=mx: return p
        j=best[1]; p=p[:j]+[p[j]+p[j+1]]+p[j+2:]
merges=[]
for t,r in sorted(rank.items(),key=lambda x:x[1]):
    if len(t)>1:
        p=bpe(t,r)
        if len(p)==2: merges.append((u(p[0]),u(p[1])))
        else: print('odd',t,p) if len(merges)<5 else None
from faster_whisper.tokenizer import _LANGUAGE_CODES as LC
import ctranslate2
langs="en zh de es ru ko fr ja pt tr pl ca nl ar sv it id hi fi vi he uk el ms cs ro da hu ta no th ur hr bg lt la mi ml cy sk te fa lv bn sr az sl kn et mk br eu is hy ne mn bs kk sq sw gl mr pa si km sn yo so af oc ka be tg sd gu am yi lo uz fo ht ps tk nn mt sa lb my bo tl mg as tt haw ln ha ba jw su".split(); assert len(langs)==99
sp=['<|endoftext|>','<|startoftranscript|>']+[f'<|{l}|>' for l in langs]+['<|translate|>','<|transcribe|>','<|startoflm|>','<|startofprev|>','<|nospeech|>','<|notimestamps|>']
vocab=[None]*50257
for t,i in rank.items(): vocab[i]=u(t)
allv=vocab+sp; allv+=['<|%.2f|>'%(i*0.02) for i in range(51865-len(allv))]
assert None not in allv and len(allv)==51865,(len(allv))
from tokenizers import Tokenizer,models,pre_tokenizers,decoders,AddedToken
tk=Tokenizer(models.BPE(vocab={v:i for i,v in enumerate(vocab)},merges=merges)); tk.pre_tokenizer=pre_tokenizers.ByteLevel(add_prefix_space=False); tk.decoder=decoders.ByteLevel()
tk.add_special_tokens([AddedToken(s,special=True) for s in allv[50257:50364]]); tk.add_tokens([AddedToken(s) for s in allv[50364:]])
assert tk.token_to_id('<|transcribe|>')==50359 and tk.token_to_id('<|0.00|>')==50364, (tk.token_to_id('<|transcribe|>'))
os.makedirs('fw-small',exist_ok=True)
spec.config.suppress_ids=[]; spec.config.suppress_ids_begin=[220,50257]; spec.config.lang_ids=list(range(50259,50358)); spec.config.alignment_heads=AH['openai/whisper-small']
spec.register_vocabulary(allv); spec.validate(); spec.optimize(quantization='int8'); spec.save('fw-small'); tk.save('fw-small/tokenizer.json'); print(os.listdir('fw-small'))

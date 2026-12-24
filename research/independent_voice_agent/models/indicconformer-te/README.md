---
license: mit
language:
- te
library_name: onnx-asr
base_model:
- ai4bharat/indicconformer_stt_te_hybrid_ctc_rnnt_large
tags:
- automatic-speech-recognition
- onnx
- nemo
pipeline_tag: automatic-speech-recognition
---

# ai4bharat-indicconformer-te-onnx

ASR model exported to ONNX for the
[onnx-asr](https://github.com/istupakov/onnx-asr) library and the
[ovos-stt-plugin-onnx-asr](https://github.com/OpenVoiceOS/ovos-stt-plugin-onnx-asr)
OpenVoiceOS STT plugin. Ships both fp32 and int8 weights.

Language: **Telugu**. Converted from [ai4bharat/indicconformer_stt_te_hybrid_ctc_rnnt_large](https://huggingface.co/ai4bharat/indicconformer_stt_te_hybrid_ctc_rnnt_large).

```python
import onnx_asr
model = onnx_asr.load_model("OpenVoiceOS/ai4bharat-indicconformer-te-onnx")
print(model.recognize("audio.wav"))
```

from pathlib import Path
def edit(f,*prs):
    p=Path(f); s=p.read_text(encoding='utf-8')
    for a,b in prs:
        assert s.count(a)==1,(f,s.count(a),a[:70]); s=s.replace(a,b)
    p.write_text(s,encoding='utf-8')
edit('app/utils/number_words.py',
 ('பன்னெண்டு பன்னிரண்டு"','பன்னெண்டு பன்னிரண்டு பனிரெண்டு பன்னிரெண்டு பனிரண்டு பனெண்டு"'),
 ('இருநூத்தி எரநூத்தி இருநூற்றி"','இருநூத்தி எரநூத்தி இருநூற்றி இரநூறு இரநூத்தி இரநூற்றி"'))
# The joined Tamil tens (இருபத்தஞ்சு) are now in the app itself (20 December, "checks for all four languages").
edit('app/utils/fact_check.py',
 (r'(?:ரெஸ்\S*\s*)?ரேட்|',r'(?:ரெஸ்\S*\s*)?(?<!பல்ஸ் )(?<!பல்ச் )(?<!ஹார்ட் )ரேட்|'),
 (r'|பல்ஸ்|பல்ச்|',r'|பல்ஸ்(?:\s*ரேட்)?|பல்ச்(?:\s*ரேட்)?|ஹார்ட்\s*ரேட்|'),
 (r'(?:nimishathu?la|நிமிஷத்து?ல)"',r'(?:nimi\s+|நிமி\s+)?(?:nimishathu?(?:la|kk?ulla?)|நிமிஷத்து?(?:ல|க்குள்))"'),
 (r'|ஆக்ஸி\S*\s*(?:கொடு',r'|ஆக்[ஸச]ி\S*\s*(?:கொடு'),
 (r'अवक्स|ஆக்ஸி"',r'अवक्स|ஆக்[ஸச]ி"'))

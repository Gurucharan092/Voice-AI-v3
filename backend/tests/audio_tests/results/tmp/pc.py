import sys; sys.path.insert(0,'.'); sys.stdout.reconfigure(line_buffering=True)
from app.services.asr_service import ASRService
import os
s=ASRService(model_name=os.path.expanduser('~/w/small-ct2'))
for a in sys.argv[1:]:
    n,l=a.split(':'); r=s.transcribe(f'tests/audio_tests/recordings/GH_TEST_{n}.m4a',language=l or None); print('\n##',a,r.language,r.asr_ms/1000,'s',r.warnings); [print(f'  {x.start:.0f}-{x.end:.0f} {x.text}') for x in r.segments]

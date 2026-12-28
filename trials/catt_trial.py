import time
from catt_tashkeel import CATTEncoderDecoder
m=CATTEncoderDecoder();t=time.time()
for s in ['يجب الاهتمام بالصحة ولا سيما في الصحة النفسية يا شباب المستقبل','ذهبت الطالبات إلى المدرسة']: print(m.do_tashkeel(s,verbose=False))
print('sec',time.time()-t)

"""TTS diagnostic — run once, then delete."""
import sys
sys.path.insert(0, 'C:/Users/aaksh/OneDrive/Desktop/final_bot/final/final/bot/backend/assistant_service')

from speech_service import text_to_speech

tests = [
    ('te', 'హలో! విజ్ఞాన్ యూనివర్సిటీ కౌన్సెలింగ్ సెంటర్‌కు స్వాగతం.'),
    ('te', 'బి.టెక్ అడ్మిషన్ కోసం EAMCET లేదా JEE Main స్కోర్ అవసరం.'),
    ('en', 'Vignan University offers B.Tech programs in CSE, AIML and Data Science.'),
]

for lang, txt in tests:
    print('--- [%s] %s' % (lang.upper(), txt[:50]))
    ok = text_to_speech(txt, lang)
    print('    Result: %s' % ('OK - audio played' if ok else 'FAILED'))

print('\nAll TTS tests done.')

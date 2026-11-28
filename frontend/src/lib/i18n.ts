// App UI text in every supported language. To add a language (e.g. Kannada):
// add its code to Lang, a column here, and the backend's replies.TEMPLATES / LANGUAGE_INFO.
import { createContext, useCallback, useContext } from 'react'

export type Lang = 'hi' | 'hinglish' | 'en'

type Entry = Record<Lang, string>

const T = {
  // Soundbox
  'sb.idle': { hinglish: 'Bolne ke liye button dabaiye.', hi: 'बोलने के लिए बटन दबाइए।', en: 'Press the button and speak.' },
  'sb.heard': { hinglish: 'Suna', hi: 'सुना', en: 'Heard' },
  'sb.hint': {
    hinglish: 'Button dabaiye aur boliye — chup hote hi bhej denge',
    hi: 'बटन दबाइए और बोलिए — चुप होते ही भेज देंगे',
    en: 'Press and speak — it sends as soon as you stop',
  },
  'sb.keyMissing': {
    hinglish: 'Awaaz band: GEMINI_API_KEY set nahi hai. Haath se entry chalti rahegi.',
    hi: 'आवाज़ बंद: GEMINI_API_KEY सेट नहीं है। हाथ से एंट्री चलती रहेगी।',
    en: 'Voice off: GEMINI_API_KEY not set. Manual entries still work.',
  },
  'sb.answerNow': { hinglish: 'Jawab boliye… (6 sec)', hi: 'जवाब बोलिए… (6 सेकंड)', en: 'Say your answer… (6 sec)' },
  'sb.micDenied': {
    hinglish: 'Mic ki anumati nahi mili. Browser mein mic allow kijiye.',
    hi: 'माइक की अनुमति नहीं मिली। ब्राउज़र में माइक की अनुमति दीजिए।',
    en: 'Microphone access was denied. Please allow the mic in your browser.',
  },
  'sb.serverDown': {
    hinglish: 'Server se connect nahi ho paya. Backend chal raha hai?',
    hi: 'सर्वर से कनेक्ट नहीं हो पाया। क्या बैकएंड चल रहा है?',
    en: "Couldn't reach the server. Is the backend running?",
  },
  'sb.quiet': { hinglish: 'Quiet mode', hi: 'शांत मोड', en: 'Quiet mode' },
  'sb.talk': { hinglish: 'Bolne ke liye dabaiye', hi: 'बोलने के लिए दबाइए', en: 'Press to talk' },
  'sb.stop': { hinglish: 'Recording rokein', hi: 'रिकॉर्डिंग रोकें', en: 'Stop recording' },
  'status.ready': { hinglish: 'Taiyaar', hi: 'तैयार', en: 'Ready' },
  'status.listening': { hinglish: 'Sun raha hoon…', hi: 'सुन रहा हूं…', en: 'Listening…' },
  'status.processing': { hinglish: 'Samajh raha hoon…', hi: 'समझ रहा हूं…', en: 'Processing…' },
  'status.clarify': { hinglish: 'Jawab chahiye', hi: 'जवाब चाहिए', en: 'Needs clarification' },
  'demo.title': { hinglish: 'Demo vakya (mic ki zaroorat nahi)', hi: 'डेमो वाक्य (माइक की ज़रूरत नहीं)', en: 'Demo phrases (no mic needed)' },
  'chips.label': { hinglish: 'Jawab chunein', hi: 'जवाब चुनें', en: 'Suggested answers' },

  // App shell
  'app.loading': { hinglish: 'Load ho raha hai…', hi: 'लोड हो रहा है…', en: 'Loading…' },
  'app.backendDown': {
    hinglish: 'Backend se connect nahi ho paya. Kya woh port 8000 par chal raha hai?',
    hi: 'बैकएंड से कनेक्ट नहीं हो पाया। क्या वह पोर्ट 8000 पर चल रहा है?',
    en: "Couldn't reach the backend. Is it running on port 8000?",
  },
  'app.serverError': { hinglish: 'Server se connect nahi ho paya.', hi: 'सर्वर से कनेक्ट नहीं हो पाया।', en: "Couldn't reach the server." },
  'app.live': { hinglish: 'Live', hi: 'लाइव', en: 'Live' },
  'app.language': { hinglish: 'Bhasha', hi: 'भाषा', en: 'Language' },
  'app.chooseLanguage': { hinglish: 'Bhasha chunein', hi: 'भाषा चुनें', en: 'Choose language' },
  'screen.home.subtitle': { hinglish: 'Dukaan ka khata', hi: 'दुकान का खाता', en: 'Shop ledger' },
  'screen.feed.title': { hinglish: 'Entries', hi: 'एंट्री', en: 'Entries' },
  'screen.feed.subtitle': { hinglish: 'Soundbox se live', hi: 'साउंडबॉक्स से लाइव', en: 'Live from the soundbox' },
  'screen.receipts.subtitle': {
    hinglish: 'Customers ko bheje gaye confirmation',
    hi: 'ग्राहकों को भेजे गए कन्फ़र्मेशन',
    en: 'Confirmations sent to customers',
  },
  'nav.home': { hinglish: 'Khata', hi: 'खाता', en: 'Ledger' },
  'nav.feed': { hinglish: 'Entries', hi: 'एंट्री', en: 'Entries' },
  'nav.receipts': { hinglish: 'WhatsApp', hi: 'WhatsApp', en: 'WhatsApp' },
  'nav.newCustomer': { hinglish: 'Naya', hi: 'नया', en: 'New' },

  // Home
  'home.totalPending': { hinglish: 'Kul baaki', hi: 'कुल बाकी', en: 'Total pending' },
  'home.owing': { hinglish: '{n} customers se lena hai', hi: '{n} ग्राहकों से लेना है', en: 'To collect from {n} customers' },
  'home.todayCredit': { hinglish: 'Aaj udhaar', hi: 'आज उधार', en: "Today's credit" },
  'home.todayCash': { hinglish: 'Aaj jama', hi: 'आज जमा', en: "Today's payments" },
  'home.customers': { hinglish: 'Customers', hi: 'ग्राहक', en: 'Customers' },
  'home.search': { hinglish: 'Naam ya number khojein', hi: 'नाम या नंबर खोजें', en: 'Search name or number' },
  'home.clearSearch': { hinglish: 'Khoj saaf karein', hi: 'खोज साफ़ करें', en: 'Clear search' },
  'home.due': { hinglish: 'baaki', hi: 'बाकी', en: 'due' },
  'home.clear': { hinglish: 'chukta', hi: 'चुकता', en: 'clear' },
  'home.noPhone': { hinglish: 'Number nahi', hi: 'नंबर नहीं', en: 'No phone' },
  'home.notFound': { hinglish: '“{q}” naam ka koi customer nahi mila.', hi: '“{q}” नाम का कोई ग्राहक नहीं मिला।', en: 'No customer named “{q}”.' },
  'home.remind': { hinglish: '{name} ko WhatsApp reminder', hi: '{name} को WhatsApp रिमाइंडर', en: 'WhatsApp reminder to {name}' },
  'home.newCustomer': { hinglish: 'Naya customer', hi: 'नया ग्राहक', en: 'New customer' },

  // Feed
  'feed.empty': {
    hinglish: 'Abhi koi entry nahi. Soundbox par boliye.',
    hi: 'अभी कोई एंट्री नहीं। साउंडबॉक्स पर बोलिए।',
    en: 'No entries yet. Speak on the soundbox to add one.',
  },
  'feed.credit': { hinglish: 'Udhaar', hi: 'उधार', en: 'Credit' },
  'feed.payment': { hinglish: 'Jama', hi: 'जमा', en: 'Paid' },
  'feed.cash': { hinglish: 'Cash', hi: 'नकद', en: 'Cash' },
  'feed.balanceCheck': { hinglish: 'Baaki poocha', hi: 'बाकी पूछा', en: 'Balance check' },
  'feed.undone': { hinglish: 'hataya gaya', hi: 'हटाया गया', en: 'undone' },
  'feed.undo': { hinglish: 'Undo {s}s', hi: 'हटाओ {s}s', en: 'Undo {s}s' },
  'feed.unknown': { hinglish: 'Pata nahi', hi: 'अज्ञात', en: 'Unknown' },
  'feed.edit': { hinglish: 'Entry badlein', hi: 'एंट्री बदलें', en: 'Edit entry' },

  // WhatsApp confirmations
  'receipts.empty': {
    hinglish: 'Har entry ke baad confirmation yahan dikhega.',
    hi: 'हर एंट्री के बाद कन्फ़र्मेशन यहां दिखेगा।',
    en: 'Confirmations appear here after each saved entry.',
  },
  'receipts.to': { hinglish: '{name} ko', hi: '{name} को', en: 'To {name}' },
  'receipts.send': { hinglish: 'WhatsApp par bhejein', hi: 'WhatsApp पर भेजें', en: 'Send on WhatsApp' },

  // Profile
  'profile.title': { hinglish: 'Khata', hi: 'खाता', en: 'Ledger' },
  'profile.back': { hinglish: 'Wapas', hi: 'वापस', en: 'Back' },
  'profile.editDetails': { hinglish: 'Details badlein', hi: 'जानकारी बदलें', en: 'Edit details' },
  'profile.since': { hinglish: '{d} se customer', hi: '{d} से ग्राहक', en: 'Customer since {d}' },
  'profile.pending': { hinglish: 'Baaki', hi: 'बाकी', en: 'Pending balance' },
  'profile.addCredit': { hinglish: 'Udhaar likho', hi: 'उधार लिखो', en: 'Add credit' },
  'profile.addPayment': { hinglish: 'Jama karo', hi: 'जमा करो', en: 'Add payment' },
  'profile.totalCredit': { hinglish: 'Kul udhaar', hi: 'कुल उधार', en: 'Total credit' },
  'profile.totalPaid': { hinglish: 'Kul jama', hi: 'कुल जमा', en: 'Total paid' },
  'profile.entries': { hinglish: 'Entries', hi: 'एंट्री', en: 'Entries' },
  'profile.noEntries': { hinglish: 'Abhi tak koi entry nahi hai.', hi: 'अभी तक कोई एंट्री नहीं है।', en: 'No entries yet.' },
  'profile.today': { hinglish: 'Aaj', hi: 'आज', en: 'Today' },
  'profile.yesterday': { hinglish: 'Kal', hi: 'कल', en: 'Yesterday' },
  'profile.mixed': { hinglish: 'Udhaar + Cash', hi: 'उधार + नकद', en: 'Credit + cash' },
  'profile.edited': { hinglish: 'badla gaya', hi: 'बदला गया', en: 'edited' },
  'profile.item': { hinglish: 'Saamaan', hi: 'सामान', en: 'Item' },
  'profile.qty': { hinglish: 'Matra', hi: 'मात्रा', en: 'Qty' },
  'profile.amount': { hinglish: 'Rakam', hi: 'रकम', en: 'Amount' },
  'profile.balanceAfter': { hinglish: 'Baad mein baaki {x}', hi: 'बाद में बाकी {x}', en: 'Balance after {x}' },
  'profile.receipt': { hinglish: 'WhatsApp receipt', hi: 'WhatsApp रसीद', en: 'WhatsApp receipt' },
  'profile.loadFailed': { hinglish: 'Profile load nahi ho paya.', hi: 'प्रोफ़ाइल लोड नहीं हो पाई।', en: "Couldn't load the profile." },

  // Keypad and edit sheets
  'keypad.sure': { hinglish: '{a} — pakka?', hi: '{a} — पक्का?', en: '{a} — are you sure?' },
  'keypad.note': { hinglish: 'Saamaan (optional) — jaise chini', hi: 'सामान (वैकल्पिक) — जैसे चीनी', en: 'Item (optional) — e.g. sugar' },
  'keypad.deleteDigit': { hinglish: 'Ek ank mitayein', hi: 'एक अंक मिटाएं', en: 'Delete digit' },
  'common.yes': { hinglish: 'Haan', hi: 'हां', en: 'Yes' },
  'common.no': { hinglish: 'Nahi', hi: 'नहीं', en: 'No' },
  'common.close': { hinglish: 'Band karein', hi: 'बंद करें', en: 'Close' },
  'common.save': { hinglish: 'Save karein', hi: 'सेव करें', en: 'Save' },
  'edit.title': { hinglish: 'Entry badlein', hi: 'एंट्री बदलें', en: 'Edit entry' },
  'edit.credit': { hinglish: 'Udhaar', hi: 'उधार', en: 'Credit' },
  'edit.cash': { hinglish: 'Cash / jama', hi: 'नकद / जमा', en: 'Cash / paid' },
  'edit.delete': { hinglish: 'Hatao', hi: 'हटाओ', en: 'Delete' },
  'edit.confirmDelete': {
    hinglish: 'Yeh entry hatayein? Baaki wapas theek ho jayega.',
    hi: 'यह एंट्री हटाएं? बाकी वापस ठीक हो जाएगा।',
    en: 'Delete this entry? The balance will be restored.',
  },

  // Customer form
  'cust.newTitle': { hinglish: 'Naya customer', hi: 'नया ग्राहक', en: 'New customer' },
  'cust.editTitle': { hinglish: 'Details badlein', hi: 'जानकारी बदलें', en: 'Edit details' },
  'cust.name': { hinglish: 'Naam', hi: 'नाम', en: 'Name' },
  'cust.phone': { hinglish: 'Mobile number (optional)', hi: 'मोबाइल नंबर (वैकल्पिक)', en: 'Mobile number (optional)' },
  'cust.aliases': { hinglish: 'Doosre naam (comma se alag)', hi: 'दूसरे नाम (कॉमा से अलग)', en: 'Other names (comma-separated)' },
  'cust.aliasesHint': { hinglish: 'jaise Mohan bhaiya, मोहन', hi: 'जैसे मोहन भैया, Mohan', en: 'e.g. Mohan bhaiya, मोहन' },
  'cust.opening': { hinglish: 'Purana baaki (optional)', hi: 'पुराना बाकी (वैकल्पिक)', en: 'Opening due (optional)' },
  'cust.create': { hinglish: 'Khata kholo', hi: 'खाता खोलो', en: 'Open account' },
  'cust.phoneInvalid': { hinglish: '10 ankon ka mobile number daaliye', hi: '10 अंकों का मोबाइल नंबर डालिए', en: 'Enter a 10-digit mobile number' },
  'cust.nameRequired': { hinglish: 'Naam zaroori hai', hi: 'नाम ज़रूरी है', en: 'Name is required' },
  'cust.forceNew': { hinglish: 'Haan, naya banao', hi: 'हां, नया बनाओ', en: 'Yes, create new' },
  'cust.forceSave': { hinglish: 'Haan, phir bhi save karo', hi: 'हां, फिर भी सेव करो', en: 'Yes, save anyway' },
  'cust.goBack': { hinglish: 'Wapas', hi: 'वापस', en: 'Go back' },

  // Relative time
  'time.now': { hinglish: 'abhi', hi: 'अभी', en: 'just now' },
  'time.sec': { hinglish: '{n} sec pehle', hi: '{n} सेकंड पहले', en: '{n}s ago' },
  'time.min': { hinglish: '{n} min pehle', hi: '{n} मिनट पहले', en: '{n}m ago' },
  'time.hour': { hinglish: '{n} ghante pehle', hi: '{n} घंटे पहले', en: '{n}h ago' },
} satisfies Record<string, Entry>

export type TKey = keyof typeof T
export type Translate = (key: TKey, vars?: Record<string, string | number>) => string

export function translate(lang: Lang, key: TKey, vars?: Record<string, string | number>): string {
  let text: string = T[key][lang] ?? T[key].en
  for (const [name, value] of Object.entries(vars ?? {})) text = text.replaceAll(`{${name}}`, String(value))
  return text
}

export const LangContext = createContext<Lang>('hinglish')

/** `const t = useT(); t('home.customers')` */
export function useT(): Translate {
  const lang = useContext(LangContext)
  return useCallback((key: TKey, vars?: Record<string, string | number>) => translate(lang, key, vars), [lang])
}

export function useLang(): Lang {
  return useContext(LangContext)
}

/** Demo commands the shopkeeper would say, per language (step-8 test commands). */
export const DEMO_PHRASES: Record<Lang, string[]> = {
  hinglish: [
    'Ramesh chacha ko ₹150 ka cheeni aur tel udhaar likh do.',
    'Suresh ₹200 ka samaan liya, ₹50 cash diya, baaki udhaar.',
    'Raju ko ₹80 ka doodh udhaar likh do.',
    'Sharma ji ka kitna baaki hai?',
    'Ramesh chacha ne ₹100 jama kar diye.',
    'Naya customer Mohan, number 98765 43210, purana baaki 500.',
  ],
  hi: [
    'रमेश चाचा को ₹150 का चीनी और तेल उधार लिख दो।',
    'सुरेश ने ₹200 का सामान लिया, ₹50 कैश दिया, बाकी उधार।',
    'राजू को ₹80 का दूध उधार लिख दो।',
    'शर्मा जी का कितना बाकी है?',
    'रमेश चाचा ने ₹100 जमा कर दिए।',
    'नया ग्राहक मोहन, नंबर 98765 43210, पुराना बाकी 500।',
  ],
  en: [
    "Add ₹150 of sugar and oil to Ramesh Chacha's account on credit.",
    'Suresh bought ₹200 of goods, paid ₹50 cash, rest on credit.',
    'Add ₹80 of milk on credit for Raju.',
    'How much does Sharma ji owe?',
    'Ramesh Chacha paid ₹100.',
    'New customer Mohan, phone 98765 43210, opening due 500.',
  ],
}

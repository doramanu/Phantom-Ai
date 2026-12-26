/** The browser's own speech functions. TypeScript does not know the listening part. */
type Heard = {
  results: ArrayLike<ArrayLike<{ transcript: string }> & { isFinal: boolean }>;
};
export type Recognition = {
  lang: string;
  interimResults: boolean;
  onresult: ((e: Heard) => void) | null;
  onerror: ((e: { error: string }) => void) | null;
  onend: (() => void) | null;
  start: () => void;
  abort: () => void;
};

export function newRecognition(): Recognition | null {
  if (typeof window === "undefined") return null;
  const w = window as unknown as Record<string, (new () => Recognition) | undefined>;
  const Found = w.SpeechRecognition ?? w.webkitSpeechRecognition;
  if (!Found) return null;
  const recognition = new Found();
  recognition.lang = "en-US";
  recognition.interimResults = true;
  return recognition;
}

export const canSpeak = () =>
  typeof window !== "undefined" && "speechSynthesis" in window;

/** Browsers load their voices late, so ask for them when the page opens. */
export function loadVoices() {
  if (canSpeak()) window.speechSynthesis.getVoices();
}

let turn = 0;

export function silence() {
  turn += 1; // the endings of what was cut off do not count
  if (canSpeak()) window.speechSynthesis.cancel();
}

/** Reads a text out, then calls `done`, but only if nothing interrupted it. */
export function speak(text: string, done: () => void) {
  silence();
  if (!canSpeak()) return done();
  const mine = turn;
  // If there is one, a voice on this computer: then no guide text leaves it.
  const voice = window.speechSynthesis
    .getVoices()
    .find((v) => v.localService && v.lang.startsWith("en"));
  // Sentence by sentence, because some browsers stop in the middle of long texts.
  const sentences = text.split(/(?<=[.!?])\s+/);
  sentences.forEach((sentence, i) => {
    const part = new SpeechSynthesisUtterance(sentence);
    part.lang = "en-US";
    if (voice) part.voice = voice;
    if (i === sentences.length - 1) {
      part.onend = part.onerror = () => {
        if (mine === turn) done();
      };
    }
    window.speechSynthesis.speak(part);
  });
}

export const HEARING_PROBLEMS: Record<string, string> = {
  "not-allowed": 
    "The microphone is blocked here. Allow it for this page, or open the page in Chrome or Edge. Typing works too.",
  "service-not-allowed": "This browser does not allow listening here. Please type instead.",
  "audio-capture": "No microphone was found. Please type instead.",
  network: "The browser's speech service could not be reached. Please type instead.",
};

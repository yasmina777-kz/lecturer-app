import { at } from "../i18n/automation";
import { useSignLang, type SignLang } from "../sign/signLanguage";

/** Switch the studied sign language. The interface language stays as the
 * user set it (RU / KZ / EN): choosing ҚЖЯ must not turn the site Kazakh. */
export function useChooseSignLang() {
  const [lang, setLang] = useSignLang();
  const choose = (next: SignLang) => setLang(next);
  return [lang, choose] as const;
}

export function SignLangSwitcher() {
  const [lang, choose] = useChooseSignLang();
  const opts: [SignLang, string, string][] = [
    ["rsl", "РЖЯ", at("Русский жестовый язык — уроки на русском", "Russian Sign Language — lessons in Russian", "Орыс ым тілі — сабақтар орысша")],
    ["ksl", "ҚЖЯ", at("Казахский жестовый язык — уроки на казахском", "Kazakh Sign Language — lessons in Kazakh", "Қазақ ым тілі — сабақтар қазақша")],
  ];
  return (
    <div className="language-switcher sign-lang-switcher">
      <div className="language-segments" role="group" aria-label={at("Жестовый язык", "Sign language", "Ым тілі")}>
        {opts.map(([code, label, title]) => (
          <button key={code} type="button" aria-pressed={lang === code} title={title} onClick={() => choose(code)}>
            {label}
          </button>
        ))}
      </div>
    </div>
  );
}

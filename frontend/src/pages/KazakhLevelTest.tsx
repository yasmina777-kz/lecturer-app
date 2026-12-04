import { useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { ArrowLeft, ArrowRight, Award, Check, X } from "lucide-react";
import { at } from "../i18n/automation";
import { useLanguage } from "../i18n";
import { shuffle } from "../sign/activities";
import { placementLevel, savePlacement } from "../sign/levelTests";
import { KslVideo, kslTopicLevel, ruOf, useKslCatalog, type KslEntry } from "./KazakhCourse";
import { KslClip } from "./KazakhTeacher";
import { useProverbs, type Proverb } from "./KazakhProverbs";
import "./sign-workspace.css";
import "./sign-vocabulary.css";
import "./fingerspell.css";
import "./course.css";

/** Placement test for Kazakh Sign Language: 12 questions on real Kazakh signer
 * videos (SURDO.KZ), 4 per level, easiest first. Words come from the topics of
 * each level of the ҚЖЯ course; the last B1 question is a signed proverb. */
type Cefr = "A1" | "A2" | "B1";
type Q =
  | { kind: "word"; cefr: Cefr; entry: KslEntry; options: KslEntry[] }
  | { kind: "proverb"; cefr: Cefr; item: Proverb; options: Proverb[] };

function build(entries: KslEntry[], proverbs: Proverb[]): Q[] {
  return (["A1", "A2", "B1"] as const).flatMap((cefr) => {
    // single signs only: multi-word labels are easy to guess from their length
    const pool = entries.filter((e) => kslTopicLevel(e.topic) === cefr && !e.label.includes(" "));
    const n = cefr === "B1" && proverbs.length >= 4 ? 3 : 4;
    const words: Q[] = shuffle(pool).slice(0, n).map((entry) => {
      const near = pool.filter((e) => e.youtube !== entry.youtube && e.topic === entry.topic);
      const far = pool.filter((e) => e.youtube !== entry.youtube && e.topic !== entry.topic);
      const others = [...shuffle(near).slice(0, 2), ...shuffle(far)].slice(0, 3);
      return { kind: "word", cefr, entry, options: shuffle([entry, ...others]) };
    });
    if (n === 3) {
      const item = shuffle(proverbs)[0];
      words.push({ kind: "proverb", cefr, item, options: shuffle([item, ...shuffle(proverbs.filter((p) => p !== item)).slice(0, 3)]) });
    }
    return words;
  });
}

export function KazakhPlacementTest() {
  const { data, error } = useKslCatalog();
  const { data: pv } = useProverbs();
  const { language } = useLanguage();
  const showRu = language !== "kk";
  const qs = useMemo(() => (data && pv ? build(data.entries, pv.proverbs) : []), [data, pv]);
  const [i, setI] = useState(0);
  const [picked, setPicked] = useState<number | null>(null);
  const [answers, setAnswers] = useState<{ cefr: Cefr; ok: boolean }[]>([]);
  if (error) return <p className="translate-status error">{at("Не удалось загрузить казахский словарь.", "Could not load the Kazakh dictionary.", "Қазақ сөздігі жүктелмеді.")}</p>;
  if (!qs.length) return <div className="sign-workspace">…</div>;
  const header = (
    <>
      <Link className="text-link back-link" to="/course">
        <ArrowLeft size={16} /> {at("Курс ҚЖЯ", "Kazakh SL course", "ҚЫТ курсы")}
      </Link>
      <div className="page-heading">
        <div>
          <span className="eyebrow">ҚЖЯ · {at("ТЕСТ УРОВНЯ", "PLACEMENT TEST", "ДЕҢГЕЙ ТЕСТІ")} · A1 → B1</span>
          <h1>{at("С какого уровня начать казахский жестовый?", "Where should you start Kazakh SL?", "Қазақ ым тілін қай деңгейден бастау керек?")}</h1>
          <p>{at("12 вопросов на видео казахских носителей: сначала простые жесты, потом сложнее, в конце — пословица. Не знаете — выберите любой ответ.", "12 questions on Kazakh signer videos, from easy to harder.", "Қазақ ым тілі иелерінің бейнелері бойынша 12 сұрақ: оңайдан қиынға, соңында — мақал.")}</p>
        </div>
      </div>
    </>
  );
  const ok = (c: Cefr) => answers.filter((a) => a.cefr === c && a.ok).length;
  const per = (c: Cefr) => answers.filter((a) => a.cefr === c).length;
  if (i >= qs.length) {
    const start = placementLevel({ A1: ok("A1"), A2: ok("A2"), B1: ok("B1") }, 4);
    const course = start === "B2" ? "B1" : start;
    return (
      <div className="sign-workspace vocab fingerspell">
        {header}
        <section className="panel fs-done">
          <Award size={40} />
          <h2>
            {start === "A1"
              ? at("Начнём с основ — уровень A1", "Let’s start with the basics — A1", "A1 деңгейінен бастаймыз")
              : start === "B2"
                ? at("Отлично! Вы знаете материал курса", "Great! You know the course material", "Керемет! Курс материалын білесіз")
                : at(`Ваш уровень: ${start}`, `Your level: ${start}`, `Деңгейіңіз: ${start}`)}
          </h2>
          <ul className="test-skills">
            {(["A1", "A2", "B1"] as const).map((c) => (
              <li key={c}><strong>{c}</strong>: {ok(c)} / {per(c)}</li>
            ))}
          </ul>
          <div className="fs-actions">
            <Link className="button primary" to={`/course?level=${course}`}>
              {at(`Начать ${course}`, `Start ${course}`, `${course} бастау`)} <ArrowRight size={16} />
            </Link>
            {course !== "A1" && <Link className="button secondary" to="/course?level=A1">{at("Всё равно с A1", "Start from A1 anyway", "Бәрібір A1-ден")}</Link>}
          </div>
        </section>
      </div>
    );
  }
  const q = qs[i];
  const correct = q.kind === "word" ? q.options.indexOf(q.entry) : q.options.indexOf(q.item);
  function choose(k: number) {
    if (picked !== null) return;
    setPicked(k);
    setAnswers((a) => [...a, { cefr: q.cefr, ok: k === correct }]);
  }
  function next() {
    const all = answers;
    setPicked(null);
    setI((n) => n + 1);
    if (i + 1 >= qs.length) {
      const c = (x: Cefr) => all.filter((a) => a.cefr === x && a.ok).length;
      const t = (x: Cefr) => all.filter((a) => a.cefr === x).length;
      savePlacement({
        level: placementLevel({ A1: c("A1"), A2: c("A2"), B1: c("B1") }, 4),
        scores: Object.fromEntries((["A1", "A2", "B1"] as const).map((x) => [x, `${c(x)}/${t(x)}`])),
        at: new Date().toISOString(),
      });
    }
  }
  return (
    <div className="sign-workspace vocab fingerspell course">
      {header}
      <div className="fs-round">
        <section className="panel fs-player">
          {q.kind === "word" ? (
            // the clip shows the word in its corner and YouTube shows the title: hide both
            <div className="ksl-quiz-video">
              <KslVideo id={q.entry.youtube} />
              <span className="ksl-mask-title" aria-hidden="true" />
              <span className="ksl-mask-word" aria-hidden="true" />
            </div>
          ) : (
            <div className="ksl-quiz-video">
              <KslClip id={q.item.youtube} wide={false} />
              <span className="ksl-mask-subtitle" aria-hidden="true" />
            </div>
          )}
        </section>
        <section className="panel fs-answer">
          <span className="eyebrow">{i + 1} / {qs.length} · {q.cefr}</span>
          <h2>{q.kind === "word" ? at("Что означает жест?", "What does the sign mean?", "Ым нені білдіреді?") : at("Какая это пословица?", "Which proverb is it?", "Бұл қай мақал?")}</h2>
          <div className="vocab-choices">
            {q.kind === "word"
              ? q.options.map((o, k) => (
                  <button key={o.youtube} className={picked === null ? "" : k === correct ? "right" : k === picked ? "wrong" : ""} onClick={() => choose(k)}>
                    {o.label.replace(/[!?]$/, "")}
                    {showRu && ruOf(o.label) && <small className="course-word-ru">{ruOf(o.label)}</small>}
                  </button>
                ))
              : q.options.map((o, k) => (
                  <button key={o.youtube} className={picked === null ? "" : k === correct ? "right" : k === picked ? "wrong" : ""} onClick={() => choose(k)}>
                    {o.kk}
                    {showRu && <small className="course-word-ru">{o.ru}</small>}
                  </button>
                ))}
          </div>
          {picked !== null && (
            <>
              <p className={`vocab-feedback ${picked === correct ? "ok" : "no"}`} role="status">
                {picked === correct ? <Check size={18} /> : <X size={18} />}
                {at("Ответ", "Answer", "Жауап")}: {q.kind === "word" ? q.entry.label : q.item.kk}
              </p>
              <button className="button primary" onClick={next}>
                {i + 1 < qs.length ? at("Дальше", "Next", "Келесі") : at("Результат", "Result", "Нәтиже")} <ArrowRight size={16} />
              </button>
            </>
          )}
        </section>
      </div>
    </div>
  );
}

import { at } from "../i18n/automation";
import { AdminAudience } from "../components/AdminAudience";
import { t, getLanguage } from "../i18n";
import { useEffect, useState } from "react";
import {
  BarChart3,
  Database,
  Hand,
  Search,
  ServerCog,
  ShieldCheck,
  Users,
  Volume2,
  Camera,
} from "lucide-react";
import { apiGet, patch, request } from "../api/httpClient";
import { useAuth } from "../context/AuthContext";
import { ErrorMessage, Loading, messageOf } from "../components/UI";
import type { UserRole } from "../types/auth";
interface AdminUser {
  id: string;
  fullName: string;
  email: string;
  role: UserRole;
  isDisabled: boolean;
  createdAt: string;
}
interface Overview {
  users: number;
  lectures: number;
  questions: number;
  completed: number;
  aiConfigured: boolean;
  aiModel: string;
  speech: string;
  database: string;
  recentQuestions: {
    id: string;
    questionText: string;
    lectureTitle: string;
    createdAt: string;
  }[];
}
export function AdminPage() {
  const { user } = useAuth();
  const [tab, setTab] = useState("overview");
  const [users, setUsers] = useState<AdminUser[]>([]);
  const [roleFilter, setRoleFilter] = useState<"all" | UserRole>("all");
  const [krsl, setKrsl] = useState<{ ready: boolean } | null>(null);
  const [overview, setOverview] = useState<Overview | null>(null);
  const [search, setSearch] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [refreshing, setRefreshing] = useState(false);
  const [updatedAt, setUpdatedAt] = useState(new Date());
  const [confirm, setConfirm] = useState<{
    title: string;
    detail: string;
    run: () => Promise<void>;
  } | null>(null);
  async function load() {
    setRefreshing(true);
    setError("");
    try {
      const [o, u] = await Promise.all([
        apiGet<Overview>("/admin/overview"),
        apiGet<AdminUser[]>("/admin/users"),
      ]);
      setOverview(o);
      setUsers(u);
      apiGet<{ ready: boolean }>("/krsl/status").then(setKrsl).catch(() => setKrsl({ ready: false }));
      setUpdatedAt(new Date());
    } catch (e) {
      setError(messageOf(e));
    } finally {
      setRefreshing(false);
    }
  }
  useEffect(() => {
    void load();
  }, []);
  async function changeUser(u: AdminUser, role: UserRole, isDisabled: boolean) {
    await patch(`/admin/users/${u.id}`, { role, isDisabled });
  }
  async function perform() {
    if (!confirm) return;
    setBusy(true);
    setError("");
    try {
      await confirm.run();
      setConfirm(null);
      await load();
    } catch (e) {
      setError(messageOf(e));
    } finally {
      setBusy(false);
    }
  }
  return (
    <div className="admin-workspace">
      <div className="page-heading">
        <div>
          <span className="eyebrow">{t("УПРАВЛЕНИЕ ПЛАТФОРМОЙ")}</span>
          <h1>{t("Админ-панель")}</h1>
          <p>{t("Пользователи, регистрации и состояние платформы.")}</p>
        </div>
        <span className="tag">
          <ShieldCheck size={15} />
          {t("Администратор")}
        </span>
      </div>
      <div className="tabs admin-tabs admin-tabs-v2" role="tablist">
        {(
          [
            ["overview", BarChart3, at("Обзор", "Overview", "Шолу")],
            ["users", Users, at("Пользователи", "Users", "Пайдаланушылар")],
            ["system", ServerCog, at("Платформа", "Platform", "Платформа")],
          ] as const
        ).map(([key, Icon, title]) => (
          <button
            key={key}
            role="tab"
            aria-selected={tab === key}
            className={tab === key ? "active" : ""}
            onClick={() => {
              setTab(key);
              setSearch("");
            }}
          >
            <Icon size={17} />
            {title}
          </button>
        ))}
      </div>
      <p className="admin-tab-hint">
        {tab === "overview"
          ? at("Сколько людей на платформе и как растёт число регистраций.", "How many people use the platform and how sign-ups grow.", "Платформадағы адамдар саны және тіркелу өсімі.")
          : tab === "users"
            ? at("Найдите человека, поменяйте роль или заблокируйте доступ.", "Find a person, change a role or block access.", "Адамды табыңыз, рөлін өзгертіңіз немесе бұғаттаңыз.")
            : at("Что сейчас работает на сайте.", "What is working on the site right now.", "Сайтта қазір не жұмыс істейді.")}
      </p>
      <ErrorMessage message={error} />
      {!overview ? (
        error ? (
          <button className="button secondary" onClick={load}>
            {t("Повторить")}
          </button>
        ) : (
          <Loading />
        )
      ) : (
        <>
          {tab === "overview" && (
            <>
              <AdminAudience users={users} updatedAt={updatedAt} refreshing={refreshing} onRefresh={load} />
            </>
          )}
          {tab === "users" && (
            <div className="panel">
              <div className="section-heading">
                <h2>
                  {t("Пользователи")}
                  <span className="count">{users.length}</span>
                </h2>
                <label className="search-field">
                  <Search size={17} />
                  <input
                    placeholder={t("Имя или email")}
                    aria-label={t("Поиск пользователей")}
                    value={search}
                    onChange={(e) => setSearch(e.target.value)}
                  />
                </label>
              </div>
              <div className="admin-role-filter" role="group" aria-label={t("Роль")}>
                {(
                  [
                    ["all", at("Все", "All", "Барлығы")],
                    ["Student", t("Студенты")],
                    ["Lecturer", t("Преподаватели")],
                    ["Admin", t("Администраторы")],
                  ] as const
                ).map(([key, label]) => (
                  <button key={key} aria-pressed={roleFilter === key} onClick={() => setRoleFilter(key)}>
                    {label}
                    <span>{key === "all" ? users.length : users.filter((u) => u.role === key).length}</span>
                  </button>
                ))}
              </div>
              <div className="table-scroll">
                <table>
                  <thead>
                    <tr>
                      <th>{t("Пользователь")}</th>
                      <th>{t("Роль")}</th>
                      <th>{t("Статус")}</th>
                      <th>{t("Регистрация")}</th>
                      <th>{t("Действие")}</th>
                    </tr>
                  </thead>
                  <tbody>
                    {users
                      .filter((u) => roleFilter === "all" || u.role === roleFilter)
                      .filter((u) =>
                        `${u.fullName} ${u.email}`
                          .toLowerCase()
                          .includes(search.toLowerCase()),
                      )
                      .map((u) => (
                        <tr key={u.id}>
                          <td>
                            <strong>
                              {u.fullName}
                              {u.id === user?.id ? t(" (вы)") : ""}
                            </strong>
                            <small>{u.email}</small>
                          </td>
                          <td>
                            <select
                              aria-label={t("Роль {0}", u.fullName)}
                              value={u.role}
                              disabled={u.id === user?.id}
                              onChange={(e) => {
                                const role = e.target.value as UserRole;
                                setConfirm({
                                  title: t("Изменить роль?"),
                                  detail: t(
                                    "{0}: {1}. Текущая сессия пользователя будет завершена.",
                                    u.fullName,
                                    role === "Admin"
                                      ? t("администратор с полным доступом")
                                      : role === "Lecturer"
                                        ? t("преподаватель")
                                        : t("студент"),
                                  ),
                                  run: () => changeUser(u, role, u.isDisabled),
                                });
                              }}
                            >
                              <option value="Student">{t("Студент")}</option>
                              <option value="Lecturer">
                                {t("Преподаватель")}
                              </option>
                              <option value="Admin">
                                {t("Администратор")}
                              </option>
                            </select>
                          </td>
                          <td>
                            <span
                              className={`status-pill ${u.isDisabled ? "off" : ""}`}
                            >
                              {u.isDisabled ? t("Заблокирован") : t("Активен")}
                            </span>
                          </td>
                          <td>
                            {new Date(u.createdAt).toLocaleDateString(
                              getLanguage(),
                            )}
                          </td>
                          <td>
                            <button
                              className="text-link"
                              disabled={u.id === user?.id}
                              onClick={() =>
                                setConfirm({
                                  title: u.isDisabled
                                    ? t("Восстановить доступ?")
                                    : t("Заблокировать пользователя?"),
                                  detail: u.email,
                                  run: () =>
                                    changeUser(u, u.role, !u.isDisabled),
                                })
                              }
                            >
                              {u.isDisabled
                                ? t("Разблокировать")
                                : t("Заблокировать")}
                            </button>
                          </td>
                        </tr>
                      ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}
          {tab === "system" && (
            <div className="panel services-panel admin-services">
              {(
                [
                  [Database, at("База данных", "Database", "Дерекқор"), overview.database.includes("Sqlite") ? at("SQLite · хранится на этом компьютере", "SQLite · stored on this computer", "SQLite · осы компьютерде") : at("PostgreSQL · аккаунты, прогресс и группы", "PostgreSQL · accounts, progress and groups", "PostgreSQL · аккаунттар, үлгерім, топтар"), true, at("Подключена", "Connected", "Қосылған")],
                  [Camera, at("Распознавание жестов РЖЯ и ҚЖЯ", "Sign recognition (RSL and KSL)", "Ымдарды тану (РЖЯ, ҚЖЯ)"), at("Буквы и слова — прямо в браузере, видео никуда не отправляется", "Letters and words, in the browser; video never leaves the device", "Әріптер мен сөздер браузерде танылады"), true, at("Работает", "Working", "Жұмыс істейді")],
                  [Hand, at("Фразы ҚЖЯ с камерой", "KSL phrases with the camera", "ҚЖЯ сөйлемдері камерамен"), at("Отдельный сервер распознавания фраз", "Separate phrase recognition server", "Сөйлемдерді тану сервері"), !!krsl?.ready, krsl?.ready ? at("Работает", "Working", "Жұмыс істейді") : at("Не подключён", "Not connected", "Қосылмаған")],
                  [Volume2, at("Озвучка", "Voice", "Дыбыстау"), at("Голосом браузера на языке пользователя", "Browser voice in the user's language", "Браузер дауысымен"), true, at("Встроена", "Built in", "Кірістірілген")],
                ] as const
              ).map(([Icon, title, detail, ok, label]) => (
                <div className="service-row" key={title}>
                  <span className={`admin-service-icon${ok ? "" : " off"}`}><Icon size={19} /></span>
                  <div>
                    <strong>{title}</strong>
                    <p>{detail}</p>
                  </div>
                  <span className={`status-pill ${ok ? "" : "off"}`}>{label}</span>
                </div>
              ))}
            </div>
          )}
        </>
      )}
      {confirm && (
        <div className="modal-backdrop" role="presentation">
          <section
            className="modal"
            role="dialog"
            aria-modal="true"
            aria-labelledby="confirm-title"
          >
            <h2 id="confirm-title">{confirm.title}</h2>
            <p>{confirm.detail}</p>
            <ErrorMessage message={error} />
            <div className="modal-actions">
              <button
                className="button secondary"
                disabled={busy}
                onClick={() => setConfirm(null)}
              >
                {t("Отмена")}
              </button>
              <button
                className="button primary"
                disabled={busy}
                onClick={perform}
              >
                {busy ? t("Выполняем…") : t("Подтвердить")}
              </button>
            </div>
          </section>
        </div>
      )}
    </div>
  );
}

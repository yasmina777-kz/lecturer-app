import { useState } from "react";
import {
  Users,
  UserPlus,
  ShieldCheck,
  LockKeyhole,
  RefreshCw,
} from "lucide-react";
import { at } from "../i18n/automation";
import { getLanguage } from "../i18n";
import { userAnalytics, type AnalyticsUser } from "../admin/analytics";
import "./admin-audience.css";
export function AdminAudience({
  users,
  updatedAt,
  refreshing,
  onRefresh,
}: {
  users: AnalyticsUser[];
  updatedAt: Date;
  refreshing: boolean;
  onRefresh: () => void;
}) {
  const [days, setDays] = useState(30);
  const data = userAnalytics(users, days, updatedAt);
  const max = Math.max(1, ...data.daily.map((d) => d.count));
  const roleNames = [
    at("Студенты", "Students", "Студенттер"),
    at("Преподаватели", "Teachers", "Оқытушылар"),
    at("Администраторы", "Administrators", "Әкімшілер"),
  ];
  const colors = ["#78c5b0", "#91bce8", "#e7ba77"];
  const dateLabel = (date: string) =>
    new Date(date + "T00:00:00Z").toLocaleDateString(getLanguage(), {
      day: "numeric",
      month: "short",
      timeZone: "UTC",
    });
  return (
    <section className="admin-audience">
      <div className="audience-heading">
        <div>
          <h2>
            {at(
              "Аудитория платформы",
              "Platform audience",
              "Платформа аудиториясы",
            )}
          </h2>
          <p>
            {at(
              "Данные зарегистрированных аккаунтов",
              "Registered account data",
              "Тіркелген аккаунттар деректері",
            )}{" "}
            ·{" "}
            {updatedAt.toLocaleTimeString(getLanguage(), {
              hour: "2-digit",
              minute: "2-digit",
            })}
          </p>
        </div>
        <button
          className="button secondary"
          onClick={onRefresh}
          disabled={refreshing}
        >
          <RefreshCw size={17} />
          {at("Обновить", "Refresh", "Жаңарту")}
        </button>
      </div>
      <div className="audience-stats">
        {[
          {
            value: data.total,
            label: at(
              "Всего пользователей",
              "Total users",
              "Барлық пайдаланушылар",
            ),
            Icon: Users,
          },
          {
            value: data.added,
            label: at(
              `Новых за ${days} дней`,
              `New in ${days} days`,
              `${days} күндегі жаңалар`,
            ),
            Icon: UserPlus,
          },
          {
            value: data.enabled,
            label: at("Доступ разрешён", "Access enabled", "Рұқсат берілген"),
            Icon: ShieldCheck,
          },
          {
            value: data.disabled,
            label: at("Заблокировано", "Disabled", "Бұғатталған"),
            Icon: LockKeyhole,
          },
        ].map(({ value, label, Icon }) => (
          <div className="panel audience-stat" key={label}>
            <Icon size={20} />
            <strong>{value.toLocaleString(getLanguage())}</strong>
            <span>{label}</span>
          </div>
        ))}
      </div>
      <div className="aud-grid">
        <div className="panel aud-card aud-reg">
          <div className="aud-card-head">
            <h3>{at("Новые регистрации", "New registrations", "Жаңа тіркелулер")}</h3>
            <div className="aud-period" role="group" aria-label={at("Период", "Period", "Кезең")}>
              {[7, 30, 90].map((n) => (
                <button key={n} aria-pressed={days === n} onClick={() => setDays(n)}>
                  {at(`${n} дн.`, `${n} d`, `${n} күн`)}
                </button>
              ))}
            </div>
          </div>
          {data.added ? (
            <>
              <p className="aud-reg-total">
                <b>{data.added}</b> {at(`за ${days} дней`, `in ${days} days`, `${days} күнде`)}
              </p>
              <div
                className="aud-bars"
                role="img"
                aria-label={at(`Регистрации за ${days} дней: ${data.added}`, `Registrations over ${days} days: ${data.added}`, `${days} күндегі тіркелулер: ${data.added}`)}
              >
                {data.daily.map((d) => (
                  <span key={d.date} title={`${dateLabel(d.date)}: ${d.count}`}>
                    <i style={{ height: `${Math.max(d.count ? 6 : 0, (d.count / max) * 100)}%` }} />
                  </span>
                ))}
              </div>
              <div className="aud-axis">
                <span>{dateLabel(data.daily[0].date)}</span>
                <span>{dateLabel(data.daily[days - 1].date)}</span>
              </div>
            </>
          ) : (
            <p className="aud-empty">
              <UserPlus size={18} />
              {at(`За последние ${days} дней новых регистраций не было.`, `No new sign-ups in the last ${days} days.`, `Соңғы ${days} күнде жаңа тіркелу болған жоқ.`)}
            </p>
          )}
        </div>
        <div className="aud-side">
          <div className="panel aud-card aud-roles">
            <h3>{at("Роли", "Roles", "Рөлдер")}</h3>
            <div className="aud-stack" aria-hidden="true">
              {data.roles.map((r, i) =>
                r.count ? <span key={r.role} style={{ flex: r.count, background: colors[i] }} /> : null,
              )}
            </div>
            <ul>
              {data.roles.map((r, i) => (
                <li key={r.role}>
                  <i style={{ background: colors[i] }} />
                  <span>{roleNames[i]}</span>
                  <b>{r.count}</b>
                </li>
              ))}
            </ul>
          </div>
          <div className="panel aud-card aud-recent">
            <h3>{at("Последние регистрации", "Latest registrations", "Соңғы тіркелулер")}</h3>
            {data.recent.length ? (
              <ul>
                {data.recent.slice(0, 5).map((u) => (
                  <li key={u.id}>
                    <span className="aud-initial" aria-hidden="true">{u.fullName.slice(0, 1).toUpperCase()}</span>
                    <span className="aud-name">
                      <b>{u.fullName}</b>
                      <small>{roleNames[["Student", "Lecturer", "Admin"].indexOf(u.role)] || u.role}</small>
                    </span>
                    <time dateTime={u.createdAt}>{new Date(u.createdAt).toLocaleDateString(getLanguage())}</time>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="aud-empty">{at("Пользователей пока нет.", "No users yet.", "Әзірге пайдаланушылар жоқ.")}</p>
            )}
          </div>
        </div>
      </div>
      <p className="audience-note">
        {at(
          "Графики показывают регистрации и роли аккаунтов. Посетители без входа и присутствие онлайн пока не отслеживаются.",
          "Charts show account registrations and roles. Anonymous visitors and online presence are not tracked yet.",
          "Графиктер аккаунт тіркелулері мен рөлдерін көрсетеді. Кірусіз келушілер мен онлайн күйі әзірге бақыланбайды.",
        )}
      </p>
    </section>
  );
}

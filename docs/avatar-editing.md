# Как менять 3D-аватара «Алекс»

Инструкция для участника команды, который правит аватара.

## 1. Доступ и код

- У вас есть право записи в репозиторий `yasmina777-kz/lecturer-app` (Collaborator).
- Скачать код:
  ```bash
  git clone https://github.com/yasmina777-kz/lecturer-app.git
  ```
- Если `git push` пишет `Permission denied` или просит пароль, значит, на компьютере git вошёл не под вашим аккаунтом. GitHub не принимает обычный пароль, есть два способа:
  - войти через **GitHub Desktop**;
  - создать токен (GitHub → Settings → Developer settings → Personal access tokens) и ввести его вместо пароля.
  Проверьте, что вы вошли как `arsendvd`.

## 2. Где лежит аватар

| Файл | Что это |
|---|---|
| `art/realistic-male/build/avatar.blend` | **исходник**: тело, лицо, одежда, скелет (Blender 4.5) |
| `frontend/public/avatars/alex/alex.glb` | модель, которую показывает сайт (экспорт из `avatar.blend`) |
| `frontend/public/avatars/alex/word-*.glb`, `letter-*.glb` | движения жестов (около 970 клипов) |
| `frontend/public/avatars/alex/catalog.json` | список клипов |
| `art/realistic-male/*.py` | скрипты сборки, одежды, экспорта и движений (подробно в `art/realistic-male/README.md`) |
| `frontend/src/components/GestureMentor3D.tsx` | плеер аватара на сайте (свет, камера, моргание) |

## 3. Внешний вид: одежда, волосы, материалы, лицо

1. Откройте `art/realistic-male/build/avatar.blend` в **Blender 4.5**.
2. Меняйте материалы, одежду, волосы или форму лица.
3. **Не меняйте** скелет: имена костей, их длину и иерархию. Все движения привязаны к нему, иначе жесты сломаются.
4. Сохраните файл и выгрузите модель для сайта:
   ```bash
   /Applications/Blender.app/Contents/MacOS/Blender -b art/realistic-male/build/avatar.blend --python art/realistic-male/export_model.py
   ```
   Скрипт перезапишет `frontend/public/avatars/alex/alex.glb`.

Полная пересборка с нуля (`build.py`, `outfit.py`) нужна только для больших изменений тела. Для неё нужно расширение MPFB 2 и пакет ассетов MakeHuman, см. README.

## 4. Проверить у себя

```bash
cd frontend && npm install && npm run dev
```

- Откройте http://localhost:5173, зарегистрируйтесь (локальный аккаунт) и зайдите в «Перевод» (`/text-to-sign`).
- Введите фразу и включите «Аватар».
- Посмотрите несколько жестов: руки не должны проходить сквозь тело и одежду.

## 5. Отправить изменения

```bash
git checkout -b avatar-<что-меняли>
git add art/realistic-male/build/avatar.blend frontend/public/avatars/alex/alex.glb
git commit -m "Avatar: <что изменили>"
git push -u origin avatar-<что-меняли>
```

Дальше откройте Pull Request на GitHub. Сайт на Vercel **не** обновляется сам от push: после слияния изменения выкладывает Ясмина.

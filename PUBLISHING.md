# Публикация пакета и описание проекта

## GitHub About

Краткое описание репозитория хранится в [`.github/about.txt`](.github/about.txt). GitHub не подхватывает его из файла автоматически. При обновлении карточки скопируйте строку в поле **Description**.

## Выпуск пакета

PyPI и Chrome Web Store требуют разовой настройки издателя. Карточку в реестре MCP
публикует CI. Папка `dist/` в git не живёт.

## Chrome Web Store

[Publish to Chrome Web Store](https://github.com/ilyautov/humanizer-ru/actions/workflows/publish-chrome.yml)
срабатывает при публикации стабильного GitHub Release с тегом `vX.Y.Z`. Сборка берёт
коммит релиза, сверяет версии тега, проекта и ZIP. Google проверяет заявку и после
одобрения выпускает обновление с текущими настройками распространения.
Один push тега или выпуск предварительной версии отправку не запускает.

### Подключить Google один раз

1. Откройте [кабинет разработчика](https://chrome.google.com/webstore/devconsole)
   под владельцем Humanizer RU. Скопируйте **Publisher ID** из настроек издателя.
   ID самого расширения уже указан в скрипте, он заканчивается на `ohpgobad`.
   Проверьте, свободна ли привязка сервисного аккаунта. Если там уже есть другой
   аккаунт, выясните, где он используется, прежде чем менять настройки.
2. Выберите или создайте [проект Google Cloud](https://console.cloud.google.com/projectcreate),
   в котором можете включать API, создавать сервисные аккаунты, управлять их
   доступом и настраивать Workload Identity Federation. Скопируйте **Project ID**.
   В [Cloud Shell](https://shell.cloud.google.com/) выполните команды, заменив
   `PROJECT_ID` своим значением. Перед запуском просмотрите [скрипт](scripts/setup_chrome_publisher.sh).

   ```bash
   git clone --depth 1 https://github.com/ilyautov/humanizer-ru.git
   cd humanizer-ru
   bash scripts/setup_chrome_publisher.sh PROJECT_ID
   ```

   Скрипт включает нужные API, создаёт сервисный аккаунт и отдельный пул
   `humanizer-cws`. Вход разрешён только этому workflow в `ilyautov/humanizer-ru`
   при публикации релиза или ручном запуске из `main`. Достаточно временного
   токена GitHub OIDC. Создавать и скачивать ключи не нужно.
3. В настройках издателя, в разделе **Service account**, привяжите адрес из
   `CWS_SERVICE_ACCOUNT`. Учитывайте, что доступ выдаётся на уровне издателя
   и может распространяться на другие его расширения.
4. В [GitHub → Settings → Secrets and variables → Actions → Variables](https://github.com/ilyautov/humanizer-ru/settings/variables/actions)
   создайте три **Repository variables**. Копируйте значения после знака `=`.

   | Переменная | Где взять значение |
   | --- | --- |
   | `CWS_PUBLISHER_ID` | Publisher ID из кабинета Chrome Web Store |
   | `CWS_WORKLOAD_IDENTITY_PROVIDER` | Строка `projects/…/providers/github` из Cloud Shell |
   | `CWS_SERVICE_ACCOUNT` | Адрес `humanizer-cws@…iam.gserviceaccount.com` из Cloud Shell |

5. В Actions выберите **Publish to Chrome Web Store → Run workflow → main → status**.
   Сверьте ID и версию расширения. Этот режим запрашивает доступ только на чтение.

### Первая отправка и повторный запуск

Для v3.35.0 выберите **main → publish**, если этой версии ещё нет в магазине
или на проверке. После выпуска тега изменился текст манифеста. Ручной запуск
собирает текущую `main` и требует, чтобы для её версии уже существовал стабильный
GitHub Release. Перед отправкой проверьте содержимое **main → preview**.
Для повтора конкретного релиза откройте его запуск и выберите **Re-run jobs**.

Режим `preview` не обращается к Google. В разделе **Artifacts** скачайте пакет
`chrome-vX.Y.Z` и распакуйте его. Внутри лежат два архива.

- `humanizer-ru-extension.zip` содержит расширение и краткое описание из манифеста.
- `humanizer-ru-store-listing-X.Y.Z.zip` содержит полное описание, четыре скриншота и
  два промобаннера. При изменении этих материалов обновите их вручную в **Store listing**
  и сохраните до отправки пакета. [Chrome Web Store API v2](https://developer.chrome.com/docs/webstore/api)
  не редактирует эти поля. В заявку могут попасть и другие сохранённые изменения
  карточки. Перед релизом проверьте черновик в кабинете издателя.

Пока отсутствуют все три переменные, релиз создаёт архивы с предупреждением.
При неполной настройке отправка завершается ошибкой. Статус `PENDING_REVIEW`
означает, что Google принял заявку. `PUBLISHED` означает публикацию. Повторная
отправка этой же версии пропускается. Если другая версия на модерации, дождитесь
решения и повторите запуск. Workflow не отменяет заявки и не публикует откаты.

Справка Google по [сервисным аккаунтам](https://developer.chrome.com/docs/webstore/service-accounts)
и [авторизации из GitHub Actions](https://github.com/google-github-actions/auth#indirect-wif).

## PyPI: пакет `ru-humanizer`

Workflow `.github/workflows/publish-pypi.yml` собирает пакет на каждый
опубликованный GitHub Release и выкладывает через Trusted Publishing: токен в
секретах не нужен, PyPI доверяет OIDC-подписи GitHub Actions.

Разовая настройка, до первого релиза после слияния:

1. Войти на https://pypi.org (аккаунт с включённой двухфакторной защитой).
2. Your account → **Publishing** → **Add a new pending publisher**.
3. Заполнить ровно так:
   - PyPI project name: `ru-humanizer`
   - Owner: `ilyautov`
   - Repository name: `humanizer-ru`
   - Workflow name: `publish-pypi.yml`
   - Environment name: оставить пустым
4. Сохранить. Проект появится на PyPI при первой успешной публикации.

Проверка после релиза: https://pypi.org/project/ru-humanizer/ отдаёт версию тега,
`pip install ru-humanizer && ru-humanizer -` читает текст из stdin. Если релиз
вышел до настройки, workflow запускается руками: Actions → Publish to PyPI →
Run workflow → тег.

Имя `humanizer-ru` на PyPI занято, поэтому пакет называется `ru-humanizer`; команды внутри называются `ru-humanizer` и
`ru-humanizer-mcp`.

## Реестр MCP: `io.github.ilyautov/humanizer-ru`

Официальный реестр https://registry.modelcontextprotocol.io читает `server.json`
из корня репозитория и проверяет, что пакет на PyPI принадлежит нам: в README
пакета (`pypi/README.md`) стоит строка `mcp-name: io.github.ilyautov/humanizer-ru`.

**Руками тут делать нечего.** Workflow `.github/workflows/publish-registry.yml`
идёт по тому же событию, что и публикация на PyPI: ждёт, пока PyPI отдаст версию
тега, входит в реестр по OIDC-подписи GitHub Actions и публикует карточку.
Пространство имён `io.github.ilyautov/*` выдаётся владельцу репозитория, поэтому
ни логина в браузере, ни токена в секретах не нужно. Так устроены и девять
остальных наших серверов.

Проверка после релиза:
`curl -s "https://registry.modelcontextprotocol.io/v0.1/servers?search=humanizer-ru"`.
В выдаче несколько версий, текущая та, у которой
`_meta["io.modelcontextprotocol.registry/official"].isLatest` равно `true`.

На каждый следующий релиз `scripts/bump_release.py --apply vX.Y.Z` двигает версию
сразу в `pyproject.toml` и `server.json`, иначе workflow остановится на сверке
версий и ничего не опубликует.

Запасной путь, если реестр отвалится: поставить издателя
(`brew install mcp-publisher`), из корня репозитория `mcp-publisher login github`
и `mcp-publisher publish`.

## Подключение сервера у клиентов

Claude Desktop, Cursor, Claude Code и другие клиенты MCP:

```json
{
  "mcpServers": {
    "humanizer-ru": {
      "command": "uvx",
      "args": ["ru-humanizer", "mcp"]
    }
  }
}
```

В Claude Code то же одной командой:

```bash
claude mcp add humanizer-ru -- uvx ru-humanizer mcp
```

Без uv: `pip install ru-humanizer`, затем `"command": "ru-humanizer-mcp"` без
аргументов.

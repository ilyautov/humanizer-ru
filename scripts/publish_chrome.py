"""Отправка пакета Humanizer RU через Chrome Web Store API v2. См. PUBLISHING.md."""

from __future__ import annotations

import argparse
import http.client
import io
import json
import os
import re
import sys
import time
import zipfile
from pathlib import Path

ITEM = "iaelpnagdohdahkcahippeadohpgobad"
HOST = "chromewebstore.googleapis.com"
PUBLISHED = {"PUBLISHED", "PUBLISHED_TO_TESTERS"}
SUBMITTED = {"PENDING_REVIEW", "STAGED"}
PACKAGE = Path("dist/humanizer-ru-extension.zip")


def version_key(version: str) -> tuple[int, ...]:
    """Chrome сравнивает до четырёх чисел и дополняет недостающие нулями."""
    if not re.fullmatch(r"(?:0|[1-9][0-9]{0,4})(?:\.(?:0|[1-9][0-9]{0,4})){0,3}", version):
        raise ValueError("Некорректная версия расширения.")
    parts = tuple(map(int, version.split(".")))
    if not 0 < max(parts) <= 65535:
        raise ValueError("Версия выходит за пределы формата Chrome.")
    return parts + (0,) * (4 - len(parts))


def check_zip(data: bytes, tag: str) -> str:
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        if archive.namelist().count("manifest.json") != 1 or archive.testzip():
            raise ValueError("Ожидается исправный ZIP расширения с манифестом в корне.")
        version = json.loads(archive.read("manifest.json")).get("version", "")
    if not re.fullmatch(r"v[0-9]+\.[0-9]+\.[0-9]+", tag) or tag != f"v{version}":
        raise ValueError("Тег vX.Y.Z должен совпадать с версией в ZIP.")
    version_key(version)
    return version


class Store:
    def __init__(self, publisher: str, token: str):
        if not re.fullmatch(r"[A-Za-z0-9_-]+", publisher) or not token:
            raise ValueError("Проверьте CWS_PUBLISHER_ID и авторизацию Google.")
        self.resource = f"publishers/{publisher}/items/{ITEM}"
        self.token = token

    def request(self, action: str, body: bytes | None = None) -> dict:
        # Фиксированный хост, без перенаправлений и повторной отправки POST.
        upload = action == "upload"
        path = ("/upload" if upload else "") + f"/v2/{self.resource}:{action}"
        headers = {"Authorization": f"Bearer {self.token}"}
        if body is not None:
            headers["Content-Type"] = "application/zip" if upload else "application/json"
        conn = http.client.HTTPSConnection(HOST, timeout=40)
        try:
            conn.request("GET" if body is None else "POST", path, body, headers)
            response = conn.getresponse()
            if not 200 <= response.status < 300:
                hint = ("Проверьте привязку сервисного аккаунта и Publisher ID."
                        if response.status in (401, 403, 404)
                        else "Проверьте статус и сообщения в кабинете перед повтором.")
                raise RuntimeError(f"{action}: HTTP {response.status}. {hint}")
            result = json.load(response)
        finally:
            conn.close()
        if (not isinstance(result, dict) or result.get("itemId", ITEM) != ITEM
                or result.get("name", self.resource) != self.resource):
            raise RuntimeError("Google вернул ответ для другого расширения или издателя.")
        if action == "fetchStatus" and not (result.get("name") or result.get("itemId")):
            raise RuntimeError("Google не подтвердил идентификатор расширения.")
        return result


def preflight(status: dict, version: str) -> bool:
    """Не заменяем чужую заявку, не отменяем проверку, не понижаем версию."""
    if status.get("takenDown") or status.get("lastAsyncUploadState") == "IN_PROGRESS":
        raise RuntimeError("Расширение снято с публикации или предыдущая загрузка ещё идёт.")
    if status.get("warned"):
        print("::warning::Проверьте предупреждение о нарушении правил в Chrome Web Store.")
    target = version_key(version)
    for key in ("submittedItemRevisionStatus", "publishedItemRevisionStatus"):
        revision = status.get(key)
        if not revision:
            continue
        state = revision.get("state")
        versions = [version_key(c.get("crxVersion", "")) for c in revision.get("distributionChannels", [])]
        if state in {"CANCELLED", "REJECTED"}:
            if target in versions:
                raise RuntimeError(f"Заявка {version} имеет статус {state}. Проверьте кабинет.")
            continue
        if state not in PUBLISHED | SUBMITTED or not versions:
            raise RuntimeError("Не удалось определить версию или статус в магазине.")
        if target in versions:
            print(f"{version} уже в магазине со статусом {state}. Повторную заявку не отправляем.")
            return False
        if state in SUBMITTED or max(versions) > target:
            raise RuntimeError("В магазине другая активная заявка или более новая версия.")
    return True


def publish(store: Store, data: bytes, version: str) -> str:
    if not preflight(store.request("fetchStatus"), version):
        return "SKIPPED"
    result = store.request("upload", data)
    state = result.get("uploadState")
    if (state == "SUCCEEDED" or result.get("crxVersion")) and result.get("crxVersion") != version:
        raise RuntimeError("Google не подтвердил версию загруженного ZIP.")
    if state == "IN_PROGRESS":
        for _ in range(30):
            time.sleep(5)
            state = store.request("fetchStatus").get("lastAsyncUploadState")
            if state not in (None, "IN_PROGRESS"):
                break
    if state != "SUCCEEDED":
        raise RuntimeError("Google не подтвердил загрузку ZIP. Проверьте статус в кабинете.")
    body = json.dumps({"publishType": "DEFAULT_PUBLISH", "skipReview": False}).encode()
    result = store.request("publish", body)
    state = result.get("state")
    if state not in PUBLISHED | SUBMITTED:
        raise RuntimeError("Google не подтвердил отправку. Проверьте заявку в кабинете.")
    if result.get("warningInfo", {}).get("warnings"):
        print("::warning::В кабинете Chrome Web Store есть предупреждения.")
    return state


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["preview", "status", "publish"])
    parser.add_argument("tag")
    args = parser.parse_args()
    data = PACKAGE.read_bytes()
    version = check_zip(data, args.tag)
    print(f"Humanizer RU {version} · {ITEM}")
    if args.mode == "preview":
        print("ZIP проверен локально. Запросов к Google нет.")
        return
    store = Store(os.environ.get("CWS_PUBLISHER_ID", ""), os.environ.get("CWS_ACCESS_TOKEN", ""))
    if args.mode == "status":
        result = store.request("fetchStatus")
        for key in ("publishedItemRevisionStatus", "submittedItemRevisionStatus", "lastAsyncUploadState",
                    "warned", "takenDown"):
            print(f"{key}: {json.dumps(result.get(key))}")
    else:
        print(f"Chrome Web Store {version}: {publish(store, data, version)}")


if __name__ == "__main__":
    try:
        main()
    except (OSError, http.client.HTTPException, RuntimeError, ValueError, zipfile.BadZipFile) as exc:
        sys.exit(str(exc))

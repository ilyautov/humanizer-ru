#!/usr/bin/env bash
# Однократная настройка в Google Cloud Shell. Запуск: bash scripts/setup_chrome_publisher.sh PROJECT_ID
# В проекте создаём отдельный пул и сервисный аккаунт без ключей и проектных ролей.
set -euo pipefail

stop_setup() { printf 'Ошибка: %s\n' "$*" >&2; exit 1; }
if [[ $# != 1 || ! $1 =~ ^[a-z][a-z0-9-]{4,28}[a-z0-9]$ ]]; then
  stop_setup "Укажите ID существующего проекта Google Cloud: bash $0 PROJECT_ID"
fi
command -v jq >/dev/null || stop_setup "Нужен jq. Запустите скрипт в Google Cloud Shell."
project=$1
name=humanizer-cws
account="$name@$project.iam.gserviceaccount.com"
repository_id=1200286794
issuer=https://token.actions.githubusercontent.com
mapping='{"google.subject":"assertion.sub","attribute.repository_id":"assertion.repository_id",
  "attribute.repository_owner_id":"assertion.repository_owner_id","attribute.workflow_ref":"assertion.workflow_ref",
  "attribute.ref":"assertion.ref","attribute.event_name":"assertion.event_name"}'
condition="assertion.repository_id == '$repository_id' && assertion.repository_owner_id == '9898202' && \
assertion.workflow_ref == 'ilyautov/humanizer-ru/.github/workflows/publish-chrome.yml@' + assertion.ref && \
((assertion.event_name == 'release' && assertion.ref.matches('^refs/tags/v[0-9]+[.][0-9]+[.][0-9]+$')) || \
(assertion.event_name == 'workflow_dispatch' && assertion.ref == 'refs/heads/main'))"

publisher_accounts() { gcloud iam service-accounts "$@" --project="$project"; }
publisher_pools() { gcloud iam workload-identity-pools "$@" --project="$project" --location=global; }

number=$(gcloud projects describe "$project" --project="$project" --format='value(projectNumber)')
[[ $number =~ ^[0-9]+$ ]] || stop_setup "Не удалось определить номер проекта."
pool="projects/$number/locations/global/workloadIdentityPools/$name"
provider="$pool/providers/github"
member="principalSet://iam.googleapis.com/$pool/attribute.repository_id/$repository_id"
role=roles/iam.workloadIdentityUser
gcloud services enable chromewebstore.googleapis.com iam.googleapis.com iamcredentials.googleapis.com \
  sts.googleapis.com --project="$project" >&2

# Аккаунт и пул должны быть либо новыми, либо полностью настроенными. Не меняем
# чужие ресурсы и не восстанавливаем доступ, который могли намеренно отозвать.
accounts=$(publisher_accounts list --format=json | jq --arg a "$account" '[.[] | select(.email == $a)] | length')
pools=$(publisher_pools list --show-deleted --format=json | jq --arg p "$pool" '[.[] | select(.name == $p)] | length')
[[ $accounts == "$pools" ]] || stop_setup "Обнаружена неполная настройка $name. Проверьте аккаунт и пул вручную."
if [[ $accounts == 0 ]]; then
  publisher_accounts create "$name" --display-name="Humanizer RU Chrome Web Store" >&2
  publisher_pools create "$name" --display-name="Humanizer RU Chrome Web Store" >&2
  publisher_pools providers create-oidc github --workload-identity-pool="$name" --issuer-uri="$issuer" \
    --attribute-mapping="$(jq -r 'to_entries | map(.key + "=" + .value) | join(",")' <<<"$mapping")" \
    --attribute-condition="$condition" >&2
fi

# principalSet действует на весь пул. Проверяем и число провайдеров, и точные
# условия доверия, включая отсутствие дополнительных аудиторий и собственных ключей.
check_publisher() {
  publisher_accounts describe "$account" --format=json |
    jq -e --arg a "$account" '.email == $a and (.disabled != true)' >/dev/null || return 1
  publisher_pools describe "$name" --format=json |
    jq -e --arg p "$pool" '.name == $p and .state == "ACTIVE" and (.disabled != true)' >/dev/null || return 1
  publisher_pools providers list --workload-identity-pool="$name" --show-deleted --format=json |
    jq -e --arg p "$provider" --arg issuer "$issuer" --argjson mapping "$mapping" --arg condition "$condition" '
      length == 1 and (.[0] | .name == $p and .state == "ACTIVE" and (.disabled != true)
        and .oidc.issuerUri == $issuer and ((.oidc.allowedAudiences // []) == [])
        and ((.oidc.jwksJson // "") == "") and .attributeMapping == $mapping
        and .attributeCondition == $condition)' >/dev/null
}

if [[ $accounts == 0 ]]; then
  # Новые объекты IAM могут стать видны с задержкой.
  for delay in 0 2 5 10 20 30; do
    sleep "$delay"
    if check_publisher; then break; fi
    [[ $delay != 30 ]] || stop_setup "Проверьте новый пул и провайдера. Доступ не выдан."
  done
  publisher_accounts get-iam-policy "$account" --format=json |
    jq -e '(.bindings // []) == []' >/dev/null || stop_setup "У нового аккаунта уже есть привязки IAM."
  publisher_accounts add-iam-policy-binding "$account" --role="$role" --member="$member" --condition=None >/dev/null
fi

check_publisher || stop_setup "Настройки аккаунта, пула или провайдера отличаются от ожидаемых."
publisher_accounts get-iam-policy "$account" --format=json |
  jq -e --arg role "$role" --arg member "$member" '.bindings == [{role: $role, members: [$member]}]' >/dev/null ||
  stop_setup "Привязки IAM сервисного аккаунта отличаются от ожидаемых. Проверьте их вручную."

printf 'CWS_WORKLOAD_IDENTITY_PROVIDER=%s\nCWS_SERVICE_ACCOUNT=%s\n' "$provider" "$account"

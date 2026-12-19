{{/*
Common helpers for the VassilFlow chart.
*/}}

{{- define "vassilflow.name" -}}
{{- default .Chart.Name .Values.nameOverride | trunc 63 | trimSuffix "-" -}}
{{- end -}}

{{- define "vassilflow.fullname" -}}
{{- $name := default .Chart.Name .Values.nameOverride -}}
{{- printf "%s-%s" .Release.Name $name | trunc 63 | trimSuffix "-" -}}
{{- end -}}

{{- define "vassilflow.chart" -}}
{{- printf "%s-%s" .Chart.Name .Chart.Version | replace "+" "_" | trunc 63 | trimSuffix "-" -}}
{{- end -}}

{{- define "vassilflow.labels" -}}
helm.sh/chart: {{ include "vassilflow.chart" . }}
app.kubernetes.io/managed-by: {{ .Release.Service }}
app.kubernetes.io/instance: {{ .Release.Name }}
{{- end -}}

{{/* StatefulSet claim templates are immutable, including their labels. Keep
     the installed data template's labels across upgrades. New templates use
     only labels that stay stable across chart versions. */}}
{{- define "vassilflow.dataClaimLabels" -}}
{{- $labels := dict
      "app.kubernetes.io/managed-by" .root.Release.Service
      "app.kubernetes.io/instance" .root.Release.Name
      "app.kubernetes.io/component" .component -}}
{{- with lookup "apps/v1" "StatefulSet" (include "vassilflow.namespace" .root) .name -}}
  {{- range .spec.volumeClaimTemplates -}}
    {{- if eq .metadata.name "data" -}}
      {{- $labels = .metadata.labels -}}
    {{- end -}}
  {{- end -}}
{{- end -}}
{{- toYaml $labels -}}
{{- end -}}

{{- define "vassilflow.selectorLabels" -}}
app.kubernetes.io/name: {{ include "vassilflow.name" . }}
app.kubernetes.io/instance: {{ .Release.Name }}
{{- end -}}

{{- define "vassilflow.namespace" -}}
{{- default .Release.Namespace .Values.namespace -}}
{{- end -}}

{{- define "vassilflow.imagePullSecrets" -}}
{{- with .Values.image.pullSecrets }}
imagePullSecrets:
{{- toYaml . | nindent 0 }}
{{- end }}
{{- end -}}

{{/* Fully-qualified image refs for the three VassilFlow images. Each takes its
     own tag (`image.<name>Tag`) when set, otherwise `image.tag`.
     When `image.registry` is empty, omit the prefix so the ref is
     `vassilflow-gateway:latest` (local-image mode, imagePullPolicy: Never). */}}
{{- define "vassilflow.gatewayImage" -}}
{{- $tag := include "vassilflow.imageTag" (dict "Values" .Values "key" "gatewayTag") -}}
{{- if .Values.image.registry -}}{{- printf "%s/%s:%s" .Values.image.registry .Values.image.gatewayImage $tag -}}
{{- else -}}{{- printf "%s:%s" .Values.image.gatewayImage $tag -}}{{- end -}}
{{- end -}}

{{- define "vassilflow.frontendImage" -}}
{{- $tag := include "vassilflow.imageTag" (dict "Values" .Values "key" "frontendTag") -}}
{{- if .Values.image.registry -}}{{- printf "%s/%s:%s" .Values.image.registry .Values.image.frontendImage $tag -}}
{{- else -}}{{- printf "%s:%s" .Values.image.frontendImage $tag -}}{{- end -}}
{{- end -}}

{{- define "vassilflow.provisionerImage" -}}
{{- $tag := include "vassilflow.imageTag" (dict "Values" .Values "key" "provisionerTag") -}}
{{- if .Values.image.registry -}}{{- printf "%s/%s:%s" .Values.image.registry .Values.image.provisionerImage $tag -}}
{{- else -}}{{- printf "%s:%s" .Values.image.provisionerImage $tag -}}{{- end -}}
{{- end -}}

{{/* Tag of one VassilFlow image: `image.<key>` when it is a non-empty string,
     otherwise `image.tag`. Takes a dict with `Values` and `key` (gatewayTag,
     frontendTag or provisionerTag). A tag that is not a string fails the
     render: `--set image.gatewayTag=20261118` arrives as an integer, which
     printf renders as `%!s(int64=20261118)`, and `default` would silently
     replace an integer 0 with `image.tag`. The check is on the type, not the
     kind: Helm 3.18.0 hands an unquoted number from a parent chart's values
     to the subchart as a json.Number, whose kind is "string", so `7.0` and
     `0123` would render as 7 and 83. */}}
{{- define "vassilflow.imageTag" -}}
{{- $value := get .Values.image .key -}}
{{- if kindIs "invalid" $value -}}{{- .Values.image.tag -}}
{{- else if not (typeIs "string" $value) -}}
{{- fail (printf "image.%s must be a string (got %s %v); quote it in YAML or set it with --set-string image.%s=..." .key (typeOf $value) $value .key) -}}
{{- else if eq (toString $value) "" -}}{{- .Values.image.tag -}}
{{- else -}}{{- toString $value -}}
{{- end -}}
{{- end -}}

{{- define "vassilflow.nginxImage" -}}
{{- printf "%s:%s" .Values.nginx.image.repository .Values.nginx.image.tag -}}
{{- end -}}

{{/* Image of the gateway's init containers (init-home, init-extensions). */}}
{{- define "vassilflow.initImage" -}}
{{- printf "%s:%s" .Values.gateway.initContainers.image.repository .Values.gateway.initContainers.image.tag -}}
{{- end -}}

{{/* A Deployment strategy. With `type: Recreate`, `rollingUpdate` is dropped:
     Kubernetes rejects the pair, and a parent chart cannot null the default
     `rollingUpdate` of this chart's values (Helm keeps subchart defaults). */}}
{{- define "vassilflow.strategy" -}}
{{- if eq (.type | default "") "Recreate" -}}{{- toYaml (omit . "rollingUpdate") -}}{{- else -}}{{- toYaml . -}}{{- end -}}
{{- end -}}

{{/* PVC name for the .vassilflow home directory. */}}
{{- define "vassilflow.homePVC" -}}
{{- printf "%s-home" (include "vassilflow.fullname" .) -}}
{{- end -}}

{{/* Name of the Secret holding provider/channel keys. */}}
{{- define "vassilflow.providerSecret" -}}
{{- if .Values.existingSecret -}}{{- .Values.existingSecret -}}
{{- else -}}{{- printf "%s-provider" (include "vassilflow.fullname" .) -}}{{- end -}}
{{- end -}}

{{/* Name of the Secret holding the app secrets (BETTER_AUTH_SECRET,
     VASSILFLOW_INTERNAL_AUTH_TOKEN, AUTH_JWT_SECRET, PROVISIONER_API_KEY,
     VASSILFLOW_CREDENTIALS_KEY).
     `existingAppSecret` points every consumer (gateway, frontend,
     provisioner) at a user-managed Secret instead and skips generating one;
     it must carry PROVISIONER_API_KEY while the provisioner is enabled and
     AUTH_JWT_SECRET for more than one gateway instance. */}}
{{- define "vassilflow.appSecret" -}}
{{- if .Values.existingAppSecret -}}{{- .Values.existingAppSecret -}}
{{- else -}}{{- printf "%s-app" (include "vassilflow.fullname" .) -}}{{- end -}}
{{- end -}}

{{/* "true" when more than one gateway instance shares the database. An explicit
     boolean `gateway.multiInstance` wins -- set it before scaling with
     `kubectl scale` or an HPA, which change the replica count without a Helm
     upgrade -- otherwise it is derived from `gateway.replicas`. */}}
{{- define "vassilflow.gatewayMultiInstance" -}}
{{- if kindIs "invalid" .Values.gateway.multiInstance -}}
{{- gt (int .Values.gateway.replicas) 1 -}}
{{- else -}}
{{- eq (toString .Values.gateway.multiInstance | lower) "true" -}}
{{- end -}}
{{- end -}}

{{/* PodDisruptionBudget minAvailable as Kubernetes accepts it: a positive
     integer or a percentage string such as "50%". Takes a dict with `value`
     (the raw values entry; unset falls back to 1) and `key` (the values path,
     named in the error). `int` on "50%" is 0 -- a budget that protects
     nothing -- so a YAML number renders as an integer, a digit string from
     --set-string becomes that integer, a percentage is preserved quoted, and
     0, "0%", more than 100% or anything else fails the render. Anything that
     is not a plain Go number is normalized with toString before the string
     branches: Helm 3.18.0 loads YAML numbers as json.Number, whose kind is
     "string" but which regexMatch and friends reject at argument validation,
     so the unoverridden default would otherwise fail every multi-replica
     render on that release. */}}
{{- define "vassilflow.pdbMinAvailable" -}}
{{- $raw := .value -}}
{{- if kindIs "invalid" $raw -}}{{- $raw = 1 -}}{{- end -}}
{{- $hint := printf "%s must be a positive integer or a percentage such as \"50%%\" (got %v); a budget of 0 protects nothing, so set %s to false instead" .key $raw (replace ".minAvailable" ".enabled" .key) -}}
{{- if or (kindIs "float64" $raw) (kindIs "int64" $raw) (kindIs "int" $raw) -}}
{{- if or (lt (int $raw) 1) (ne (float64 (int $raw)) (float64 $raw)) -}}{{- fail $hint -}}{{- end -}}
{{- int $raw -}}
{{- else -}}
{{- $text := toString $raw -}}
{{- if regexMatch "^[0-9]+$" $text -}}
{{- if lt (atoi $text) 1 -}}{{- fail $hint -}}{{- end -}}
{{- atoi $text -}}
{{- else if regexMatch "^[0-9]+%$" $text -}}
{{- $percent := atoi (trimSuffix "%" $text) -}}
{{- if or (lt $percent 1) (gt $percent 100) -}}{{- fail $hint -}}{{- end -}}
{{- $text | quote -}}
{{- else -}}
{{- fail $hint -}}
{{- end -}}
{{- end -}}
{{- end -}}

{{/* The Service shares its name with the StatefulSet. Kubernetes appends
     "-0" for the Pod hostname and "-<hash>" for the controller-revision-hash
     label. Reserve 11 of the label's 63 characters for the latter. Credential
     Secrets keep their original names for lookups during upgrades. */}}
{{- define "vassilflow.bundledServiceName" -}}
{{- $name := printf "%s-%s" (include "vassilflow.fullname" .root) .component -}}
{{- if gt (len $name) 52 -}}
{{- $prefix := .root.Release.Name | replace "." "-" | trunc 24 | trimSuffix "-" -}}
{{- printf "%s-%s-%.12s" .component $prefix (sha256sum $name) -}}
{{- else -}}
{{- $name -}}
{{- end -}}
{{- end -}}

{{/* StatefulSet PVCs survive uninstall. Check for the old claim on both
     install and upgrade before a renamed StatefulSet can request an empty one. */}}
{{- define "vassilflow.checkBundledDataClaim" -}}
{{- $oldClaim := printf "data-%s-%s-0" (include "vassilflow.fullname" .root) .component -}}
{{- $newClaim := printf "data-%s-0" (include "vassilflow.bundledServiceName" .) -}}
{{- if ne $oldClaim $newClaim -}}
  {{- $ns := include "vassilflow.namespace" .root -}}
  {{- if and (not (lookup "v1" "PersistentVolumeClaim" $ns $newClaim)) (lookup "v1" "PersistentVolumeClaim" $ns $oldClaim) -}}
    {{- fail (printf "Bundled %s StatefulSet rename: PVC %s/%s exists. Restore its data into %s/%s before continuing (see docs/guide/deployment.md#helm-service-names)." .component $ns $oldClaim $ns $newClaim) -}}
  {{- end -}}
{{- end -}}
{{- end -}}

{{/* Name of the postgres StatefulSet/Service. */}}
{{- define "vassilflow.postgresFullname" -}}
{{- include "vassilflow.bundledServiceName" (dict "root" . "component" "postgres") -}}
{{- end -}}

{{/* Name of the operator-managed postgres Secret, or empty when the chart owns
     the credentials. This is the only place the precedence chain is encoded:
     databaseUrlSecret, the gateway's DATABASE_URL, the StatefulSet's
     POSTGRES_PASSWORD and postgres-secret.yaml's render gate all read it, so a
     source added here cannot make them disagree.

     `default` rather than `or`: `or` returns its last operand even when falsy,
     so `existingSecret: false` (or `0`) would render the literal name
     "false". Chaining `default` keeps the old if/else-if truthiness and yields
     an empty string for any falsy value. */}}
{{- define "vassilflow.databaseUserSecret" -}}
{{- .Values.postgresql.external.existingSecret | default .Values.postgresql.existingSecret | default "" -}}
{{- end -}}

{{/* Name of the Secret holding DATABASE_URL (and, in bundled mode, the
     postgres superuser password). Resolution order:
       1. postgresql.external.existingSecret (user-managed, key=database-url)
       2. postgresql.existingSecret          (user-managed, bundled image)
       3. chart-managed secret `<release>-postgres`
     Only #3 is created by this chart; #1/#2 must exist already. */}}
{{- define "vassilflow.databaseUrlSecret" -}}
{{- include "vassilflow.databaseUserSecret" . | default (printf "%s-postgres" (include "vassilflow.fullname" .)) -}}
{{- end -}}

{{/* Reuse the installed rollout marker while the Secret holds the desired DSN.
     Offline renderers can supply their own non-secret revision. */}}
{{- define "vassilflow.externalPostgresRevision" -}}
{{- if and (not .Values.postgresql.enabled) .Values.postgresql.external.databaseUrl (not (include "vassilflow.databaseUserSecret" .)) -}}
{{- with .Values.postgresql.external.rolloutRevision -}}
{{- printf "manual-%s" . -}}
{{- else -}}
{{- $secret := lookup "v1" "Secret" (include "vassilflow.namespace" .) (include "vassilflow.databaseUrlSecret" .) -}}
{{- $revision := printf "helm-%d" .Release.Revision -}}
{{- if eq (dig "data" "database-url" "" $secret) (.Values.postgresql.external.databaseUrl | b64enc) -}}
{{- $revision = dig "metadata" "annotations" "vassilflow.io/postgres-revision" $revision $secret -}}
{{- end -}}
{{- $revision -}}
{{- end -}}
{{- end -}}
{{- end -}}

{{/* A manual revision can contain characters that are invalid in a Secret key.
     Hash only the public revision so the key reveals nothing about the DSN. */}}
{{- define "vassilflow.databaseUrlKey" -}}
{{- if . -}}database-url-{{ sha256sum . }}{{- else -}}database-url{{- end -}}
{{- end -}}

{{/* Name of the redis StatefulSet/Service. */}}
{{- define "vassilflow.redisFullname" -}}
{{- include "vassilflow.bundledServiceName" (dict "root" . "component" "redis") -}}
{{- end -}}

{{/* Name of the Secret holding the redis stream-bridge URL (key `redis-url`,
     plus `redis-password` in bundled mode when a password is set). Resolution:
       1. redis.external.existingSecret (user-managed, key=redis-url)
       2. redis.existingSecret          (user-managed, bundled image)
       3. chart-managed secret `<release>-redis`
     Only #3 is created by this chart; #1/#2 must exist already. */}}
{{- define "vassilflow.redisUrlSecret" -}}
{{- include "vassilflow.redisUserSecret" . | default (printf "%s-redis" (include "vassilflow.fullname" .)) -}}
{{- end -}}

{{/* Name of the operator-managed redis Secret, or empty when the chart owns the
     credentials. Only the chart-managed Secret is created by this chart, and
     only there is the AUTH password known at render time — a user-managed
     Secret may or may not carry `redis-password`.

     Same truthiness rule as databaseUserSecret: `default` (not `or`) so a
     falsy `existingSecret` yields an empty string instead of the literal name
     "false". */}}
{{- define "vassilflow.redisUserSecret" -}}
{{- .Values.redis.external.existingSecret | default .Values.redis.existingSecret | default "" -}}
{{- end -}}

{{/* Args for the bundled redis container. With a user-managed Secret the
     password is only knowable at runtime, so the container reads
     `redis-password` from that Secret and enables AUTH only when the value is
     nonempty. This keeps a `redis-url`-only Secret in no-auth mode instead of
     failing to start, and keeps a stale `redis.auth.password` from winning over
     the user-managed Secret (values.yaml documents it as ignored there). */}}
{{- define "vassilflow.redisServerArgs" -}}
{{- if include "vassilflow.redisUserSecret" . -}}
if [ -n "$REDIS_PASSWORD" ]; then exec redis-server --appendonly yes --requirepass "$REDIS_PASSWORD"; fi; exec redis-server --appendonly yes
{{- else if .Values.redis.auth.password -}}
exec redis-server --appendonly yes --requirepass "$REDIS_PASSWORD"
{{- else -}}
exec redis-server --appendonly yes
{{- end -}}
{{- end -}}

{{/* Readiness/liveness command for the bundled redis container. Mirrors
     redisServerArgs so the probes authenticate exactly when the server has a
     password — otherwise a password-protected server reports itself unhealthy. */}}
{{- define "vassilflow.redisPingCommand" -}}
{{- if include "vassilflow.redisUserSecret" . -}}
if [ -n "$REDIS_PASSWORD" ]; then redis-cli --no-auth-warning -a "$REDIS_PASSWORD" ping; else redis-cli ping; fi
{{- else if .Values.redis.auth.password -}}
redis-cli --no-auth-warning -a "$REDIS_PASSWORD" ping
{{- else -}}
redis-cli ping
{{- end -}}
{{- end -}}

{{/* Whether any redis stream-bridge backend is configured (bundled StatefulSet,
     external URL, or a user-managed Secret). Drives the env injection in the
     gateway deployment. */}}
{{- define "vassilflow.redisConfigured" -}}
{{- or .Values.redis.enabled .Values.redis.external.redisUrl (include "vassilflow.redisUserSecret" .) -}}
{{- end -}}

{{/* SHA256 checksums of the ConfigMaps. Mount these as pod-template
     annotations: ConfigMaps mounted via subPath do NOT receive live updates,
     so a `helm upgrade` that only changes a ConfigMap would leave pods on stale
     config. A checksum annotation makes any content change alter the pod spec,
     which triggers a rolling restart. */}}
{{- define "vassilflow.configChecksum" -}}
{{- include (print $.Template.BasePath "/configmap-config.yaml") . | sha256sum -}}
{{- end -}}

{{- define "vassilflow.extensionsChecksum" -}}
{{- include (print $.Template.BasePath "/configmap-extensions.yaml") . | sha256sum -}}
{{- end -}}

{{- define "vassilflow.nginxChecksum" -}}
{{- include (print $.Template.BasePath "/configmap-nginx.yaml") . | sha256sum -}}
{{- end -}}

{{/* Percent-encode a string for safe interpolation into a URL userinfo
     (password) segment of a DSN. Sprig lacks urlqueryescape, and
     regexReplaceAllLiteral treats `replacement` as a regex template so chars
     like `[`, `]`, `?` break it - so we chain plain `replace` calls instead.
     `%` is encoded first to avoid double-encoding the percent signs emitted
     for the other characters. Covers the URL-special chars a managed-DB
     password might contain (`@ : / # ? % [ ]` and space). */}}
{{- define "vassilflow.urlEscape" -}}
{{- $s := . -}}
{{- $s = replace "%" "%25" $s -}}
{{- $s = replace "@" "%40" $s -}}
{{- $s = replace ":" "%3A" $s -}}
{{- $s = replace "/" "%2F" $s -}}
{{- $s = replace "#" "%23" $s -}}
{{- $s = replace "?" "%3F" $s -}}
{{- $s = replace "[" "%5B" $s -}}
{{- $s = replace "]" "%5D" $s -}}
{{- $s = replace " " "%20" $s -}}
{{- $s -}}
{{- end -}}

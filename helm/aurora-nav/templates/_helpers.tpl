{{/* DNS labels for Services, even with long, dotted or numeric release names. */}}
{{- define "aurora.name" -}}
{{- $root := index . 0 -}}
{{- $suffix := index . 1 -}}
{{- $name := printf "%s-%s" $root.Release.Name $suffix -}}
{{- if not (regexMatch "^[a-z0-9]([-a-z0-9]*[a-z0-9])?$" $suffix) -}}
  {{- fail (printf "Invalid resource suffix %q" $suffix) -}}
{{- else if and (le (len $name) 63) (regexMatch "^[a-z][-a-z0-9]*$" $name) -}}
  {{- $name -}}
{{- else -}}
  {{- printf "a-%s-%s" ($name | replace "." "-" | trunc 50) (sha256sum $name | trunc 8) -}}
{{- end -}}
{{- end -}}

{{- define "aurora.selector" -}}
app.kubernetes.io/name: {{ (index . 0).Chart.Name }}
app.kubernetes.io/instance: {{ (index . 0).Release.Name | quote }}
app.kubernetes.io/component: {{ index . 1 | quote }}
{{- end -}}

{{- define "aurora.labels" -}}
{{ include "aurora.selector" . }}
app.kubernetes.io/managed-by: {{ (index . 0).Release.Service | quote }}
{{- end -}}

{{- define "aurora.image" -}}
{{- if .digest -}}
  {{- printf "%s@%s" .repository .digest | quote -}}
{{- else -}}
  {{- printf "%s:%s" .repository (required "An image tag or digest is required" .tag) | quote -}}
{{- end -}}
{{- end -}}

{{- define "aurora.podSettings" -}}
automountServiceAccountToken: false
{{- with .Values.global.imagePullSecrets }}
imagePullSecrets:
  {{- toYaml . | nindent 2 }}
{{- end }}
{{- end -}}

{{- define "aurora.securityContext" -}}
runAsNonRoot: true
runAsUser: {{ . }}
runAsGroup: {{ . }}
fsGroup: {{ . }}
seccompProfile:
  type: RuntimeDefault
{{- end -}}

{{- define "aurora.containerSecurity" -}}
allowPrivilegeEscalation: false
capabilities:
  drop: ["ALL"]
{{- end -}}

{{- define "aurora.claim" -}}
{{ default (include "aurora.name" (list . "uploads")) .Values.storage.existingClaim }}
{{- end -}}

{{- define "aurora.backendEnv" -}}
{{- $root := index . 0 -}}
{{- $role := index . 1 -}}
{{- $values := $root.Values -}}
{{- $secret := default (include "aurora.name" (list $root "credentials")) $values.credentials.existingSecret -}}
- name: DATABASE_URL
  valueFrom:
    secretKeyRef:
      name: {{ $secret | quote }}
      key: {{ ternary $values.migrations.databaseKey "database-url" (eq $role "migration") | quote }}
- name: SECRET_KEY
  valueFrom:
    secretKeyRef:
      name: {{ $secret | quote }}
      key: jwt-secret
- name: ENVIRONMENT
  value: {{ $values.global.environment | quote }}
- name: DEBUG
  value: "false"
{{- if ne $role "migration" }}
- name: REDIS_URL
  valueFrom:
    secretKeyRef:
      name: {{ $secret | quote }}
      key: redis-url
- name: UPLOAD_DIR
  value: /app/uploads
- name: ML_MODELS_DIR
  value: /app/uploads/models
{{- end }}
{{- if eq $role "backend" }}
- name: CORS_ORIGINS
  value: {{ default (printf "https://%s" $values.global.domain) $values.backend.corsOrigins | quote }}
{{- end }}
{{- end -}}

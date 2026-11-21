#!/bin/bash
# Statusline espectacular — datos reales del stdin que pasa Claude Code
# Rendimiento: en Windows cada proceso externo cuesta ~300 ms, así que se usa un solo jq
# y builtins de bash (printf -v, read) en lugar de date/awk/tr/stat y subshells $(...).
input=$(cat)

# ── Hora actual y frame de animación (1 Hz, sin procesos externos) ─────────
printf -v now_s '%(%s)T' -1
anim_frame=$(( now_s % 13 ))        # 0..12: recorre los 10 bloques + 2 de pausa
pulse_frame=$(( now_s % 4 ))        # 0..3: breathing del dot "live"

# ── Un solo jq: campos del stdin separados por \x1f ────────────────────────
# (\x1f y no tabulador: read junta separadores de espacio en blanco y un campo vacío desplazaría el resto)
# has_rl = 1 si Claude Code envió rate_limits (no lo envía hasta la primera respuesta de la sesión)
IFS=$'\x1f' read -r model_id model_display effort cwd lines_add lines_del \
    has_rl rl_5h rl_5h_reset rl_7d rl_7d_reset < <(
    jq -r '[
        (.model.id // ""), (.model.display_name // ""),
        (.effort.level // .output_config.effort // "med"),
        (.workspace.current_dir // .cwd // ""),
        (.cost.total_lines_added // 0), (.cost.total_lines_removed // 0),
        (if .rate_limits.five_hour or .rate_limits.seven_day then 1 else 0 end),
        (.rate_limits.five_hour.used_percentage // 0 | floor), (.rate_limits.five_hour.resets_at // 0),
        (.rate_limits.seven_day.used_percentage // 0 | floor), (.rate_limits.seven_day.resets_at // 0)
    ] | map(tostring) | join("\u001f")' <<< "$input" 2>/dev/null)
rl_7d_reset="${rl_7d_reset%$'\r'}"   # jq en Windows termina la línea con \r\n

# claude-sonnet-4-7 → Sonnet 4.7 · claude-opus-4-7 → Opus 4.7 · claude-haiku-4-5 → Haiku 4.5
if [[ "$model_id" =~ claude-(opus|sonnet|haiku)-([0-9]+)-([0-9]+) ]]; then
    model="${BASH_REMATCH[1]^} ${BASH_REMATCH[2]}.${BASH_REMATCH[3]}"
elif [ -n "$model_display" ]; then
    model="$model_display"
else
    model="Claude"
fi
[ "$effort" = "medium" ] && effort="med"

# ── Último rate_limits conocido ────────────────────────────────────────────
# Con datos: se guardan en el archivo. Sin datos (sesión recién retomada): se muestran los guardados
# marcados con "*", salvo que su ventana ya se haya reiniciado (entonces no se sabe el valor).
rl_last="${STATUSLINE_RL_LAST:-$HOME/.claude/ratelimit-last.txt}"
stale_5h=""; stale_7d=""
if [ "${has_rl:-0}" = "1" ]; then
    printf '%s %s %s %s\n' "$rl_5h" "$rl_5h_reset" "$rl_7d" "$rl_7d_reset" > "$rl_last"
elif [ -f "$rl_last" ]; then
    read -r l5 l5r l7 l7r < "$rl_last"
    l7r="${l7r%$'\r'}"
    if [ "${l5r:-0}" -gt "$now_s" ]; then rl_5h=$l5; rl_5h_reset=$l5r; stale_5h=1; fi
    if [ "${l7r:-0}" -gt "$now_s" ]; then rl_7d=$l7; rl_7d_reset=$l7r; stale_7d=1; fi
fi

# ── Ruta relativa al home (~/Sandbox/statusline) ───────────────────────────
# cwd llega como C:\Users\...; se normaliza a / y se compara con USERPROFILE sin distinguir mayúsculas
folder="${cwd//\\//}"
home_n="${USERPROFILE:-$HOME}"; home_n="${home_n//\\//}"   # macOS/Linux: no USERPROFILE, use HOME
if [ -n "$home_n" ] && [[ "${folder,,}" == "${home_n,,}"* ]]; then
    folder="~${folder:${#home_n}}"
fi
[ -z "$folder" ] && folder="~"

# ── Modo caveman activo (el plugin guarda el nivel en ~/.claude/.caveman-active) ──
caveman=""
[ -f "$HOME/.claude/.caveman-active" ] && read -r caveman < "$HOME/.claude/.caveman-active"
caveman="${caveman//[[:space:]]/}"

# ── Tiempo hasta reset (formato "2h" / "3d 5h") ────────────────────────────
# "—" = sin ventana abierta (API no envía resets_at aún)
# "ya" = reset vencido (caso real y raro)
# Resultado en la variable cuyo nombre se pasa como 2º argumento (evita subshell)
fmt_reset() {
    local target=${1:-0} out
    if [ "$target" -le 0 ]; then out="—"
    else
        local diff=$((target - now_s))
        if [ "$diff" -le 0 ]; then out="ya"
        else
            local d=$(( diff / 86400 )) h=$(( (diff % 86400) / 3600 )) m=$(( (diff % 3600) / 60 ))
            if   [ "$d" -gt 0 ] && [ "$h" -gt 0 ]; then out="${d}d ${h}h"
            elif [ "$d" -gt 0 ];                   then out="${d}d"
            elif [ "$h" -gt 0 ] && [ "$m" -gt 0 ]; then out="${h}h ${m}m"
            elif [ "$h" -gt 0 ];                   then out="${h}h"
            elif [ "$m" -gt 0 ];                   then out="${m}m"
            else                                        out="<1m"
            fi
        fi
    fi
    printf -v "$2" '%s' "$out"
}
fmt_reset "$rl_5h_reset" rst_5h
fmt_reset "$rl_7d_reset" rst_7d

# ── Barra multicolor verde→amarillo→rojo: uso de la sesión 5h (10 bloques) ──
width=10
filled=$(( (${rl_5h:-0} * width + 50) / 100 ))
[ "$filled" -gt "$width" ] && filled=$width
bar=""
for ((i=0; i<width; i++)); do
    pos=$(( (2*i + 1) * 5 ))           # centro del bloque en %: 5, 15, 25… 95
    if [ "$pos" -le 50 ]; then
        r=$(( pos * 255 / 50 )); g=255
    else
        r=255; g=$(( (100 - pos) * 255 / 50 ))
    fi
    if [ "$i" -lt "$filled" ]; then
        # Shimmer premium: el bloque en la posición de la animación gana brillo
        if [ "$i" -eq "$anim_frame" ]; then
            br=$(( (r + 255) / 2 ))
            bg=$(( (g + 255) / 2 ))
            bar+="\033[1m\033[38;2;${br};${bg};200m█\033[22m"
        else
            bar+="\033[38;2;${r};${g};0m█"
        fi
    else
        # Traza tenue del shimmer al pasar por bloques vacíos
        if [ "$i" -eq "$anim_frame" ]; then
            bar+="\033[38;2;110;110;110m█"
        else
            bar+="\033[38;2;60;60;60m█"
        fi
    fi
done
bar+="\033[0m"

# ── Dot "live" pulsante (breathing verde, 4 frames) ────────────────────────
case "$pulse_frame" in
    0) live_dot="\033[38;2;40;170;80m●\033[0m" ;;
    1) live_dot="\033[38;2;80;215;120m●\033[0m" ;;
    2) live_dot="\033[1m\033[38;2;140;255;180m●\033[22m\033[0m" ;;
    3) live_dot="\033[38;2;80;215;120m●\033[0m" ;;
esac

# ── Rate limits con color según severidad (resultado en variable, sin subshell) ──
color_pct() {
    local p=${1:-0} c
    if   [ "$p" -gt 85 ]; then c="\033[1;31m"
    elif [ "$p" -gt 60 ]; then c="\033[1;33m"
    else                        c="\033[1;32m"
    fi
    printf -v "$2" '%s' "$c"
}
color_pct "$rl_5h" c5h
color_pct "$rl_7d" c7d
RST="\033[0m"

# ── Salida ─────────────────────────────────────────────────────────────────
cave_seg=""
[ -n "$caveman" ] && cave_seg=" │ caveman: ${caveman}"
# "*" tenue = último dato conocido, pendiente de actualizar
mark="\033[2m*\033[22m"
mark_5h=""; [ -n "$stale_5h" ] && mark_5h=$mark
mark_7d=""; [ -n "$stale_7d" ] && mark_7d=$mark
echo -e "$live_dot $folder │ $model ($effort) │ $bar ${c5h}${rl_5h}%${RST}${mark_5h} (reset en ${rst_5h}) │ \033[32m+${lines_add}\033[0m \033[31m-${lines_del}\033[0m │ Semana: ${c7d}${rl_7d}%${RST}${mark_7d} (reset en ${rst_7d})${cave_seg}"

#!/usr/bin/env bash
# ui_probe.sh: start the question page's server against the current run, exercise every
# endpoint the page uses (including one real answer from Gemma), check the question log,
# and stop the server it started. Run it through bv so it uses the run's config:
#
#   $B sh $RUN ui-probe -- "ASK_UI_CORPUS=mini $PWD/.claude/skills/verify-bookrag/bin/ui_probe.sh"
#
# Env: ASK_UI_CORPUS (default gutenberg), ASK_UI_PORT (default 8799, not the owner's 8765),
# PROBE_QUESTION. Needs Ollama running with the models in the run config's [ollama].
# Exits 1 on the first failed check.
set -uo pipefail
REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../../.." && pwd)"
export ASK_UI_PORT="${ASK_UI_PORT:-8799}" ASK_UI_CORPUS="${ASK_UI_CORPUS:-gutenberg}"
QUESTION="${PROBE_QUESTION:-Who visits Scrooge first, and why?}"
BASE="http://127.0.0.1:$ASK_UI_PORT"
fail() { echo "FAIL $*"; kill "$pid" 2>/dev/null; exit 1; }

if curl -sf "$BASE/" > /dev/null; then echo "FAIL port $ASK_UI_PORT is already in use"; exit 1; fi
uv run --project "$REPO" python "$REPO/scripts/ask_ui/server.py" > ui_server.log 2>&1 &
pid=$!
for _ in $(seq 30); do curl -sf "$BASE/" > /dev/null && break; sleep 1; done
curl -sf "$BASE/" | grep -q "Ask the books" || fail "page did not load (see ui_server.log)"
echo "ok   page loads on $BASE (server pid $pid, corpus $ASK_UI_CORPUS)"

books=$(curl -sf "$BASE/api/books") || fail "/api/books"
book_id=$(echo "$books" | python3 -c "import json,sys; b=json.load(sys.stdin); print(b[0]['id'])")
echo "ok   /api/books: $(echo "$books" | python3 -c "import json,sys; print(len(json.load(sys.stdin)))") books, first $book_id"

q=$(python3 -c "import urllib.parse,sys; print(urllib.parse.quote(sys.argv[1]))" "$QUESTION")
for method in dense bm25; do
  hits=$(curl -sf "$BASE/api/search?k=3&method=$method&book=$book_id&q=$q") || fail "/api/search $method"
  n=$(echo "$hits" | python3 -c "import json,sys; h=json.load(sys.stdin); print(len(h)); [print('       ', x['score'], x['chapter'][:50]) for x in h]")
  echo "ok   /api/search method=$method: $n"
done
code=$(curl -s -o /dev/null -w "%{http_code}" "$BASE/api/search?method=nope&q=$q")
[[ "$code" == 400 ]] || fail "unknown search method gave HTTP $code, expected 400"
echo "ok   unknown search method -> 400"

passages=$(curl -sf "$BASE/api/search?k=8&method=dense&book=$book_id&q=$q")
body=$(python3 - "$QUESTION" "$passages" <<'PY'
import json, sys
question, passages = sys.argv[1], json.loads(sys.argv[2])
text = "\n\n".join(f"[{i + 1}] {p['text']}" for i, p in enumerate(passages))
print(json.dumps({
    "model": "gemma4:12b-it-qat", "stream": True, "think": False,
    "options": {"num_ctx": 32768, "temperature": 0.2},
    "log": {"mode": "whole book", "method": "dense", "question": question, "probe": True},
    "messages": [
        {"role": "system", "content": "Answer only from the numbered passages and cite them like [2]. "
                                      "If they don't contain the answer, reply exactly: The passages don't say."},
        {"role": "user", "content": f"{text}\n\nQuestion: {question}"},
    ],
}))
PY
)
answer=$(curl -sf -X POST "$BASE/api/chat" --data "$body" | python3 -c "
import json,sys
lines=[json.loads(l) for l in sys.stdin if l.strip()]
print(''.join(l.get('message',{}).get('content','') for l in lines))
print('DONE' if lines and lines[-1].get('done') else 'NOT DONE')") || fail "/api/chat"
echo "$answer" | tail -1 | grep -q DONE || fail "/api/chat stream did not finish"
echo "ok   /api/chat streamed an answer: $(echo "$answer" | head -c 300 | tr '\n' ' ')"

log="data/ask_ui_log.jsonl"
tail -1 "$log" 2>/dev/null | grep -q '"probe": true' || fail "question not in $log"
echo "ok   question and answer logged to $log"

curl -sf "$BASE/api/temps" | grep -q gpu_c && echo "ok   /api/temps reports the GPU" || echo "note /api/temps has no GPU reading"
kill "$pid"; wait "$pid" 2>/dev/null
echo "ok   server stopped"

import sys
sys.path.insert(0, "tools")
from assets import fetch, image as I
bad = []
e = I.estimate("gemini-nano-banana-2.1", "1K", 0, "x" * 40)
if abs(e["amount"] - (0.0336 + 60 * 1.5e-6 + 2000 * 7.5e-6)) > 1e-9 or I.estimate("gemini-3-pro-image", "4K", 2, "")["picture"] != 0.24:
    bad.append(f"estimate: {e}")
u = {"total_input_tokens": 52, "total_output_tokens": 1132, "output_tokens_by_modality": [{"modality": "image", "tokens": 1120}, {"modality": "text", "tokens": 12}], "total_thought_tokens": 310}
if I.cost_of("gemini-nano-banana-2.1", u, 9)[0] != 0.036093 or I.cost_of("gemini-3-pro-image", {"promptTokenCount": 10, "candidatesTokenCount": 1120,
        "candidatesTokensDetails": [{"modality": "IMAGE", "tokenCount": 1120}]}, 9)[0] != round(10 * 2e-6 + 1120 * 120e-6, 6) or I.cost_of("gemini-3-pro-image", {}, 0.2)[0] != 0.2:
    bad.append("cost_of: the usage of either API's answer")
png = b"\x89PNG\r\n\x1a\n" + b"\0\0\0\rIHDR" + (64).to_bytes(4, "big") + (36).to_bytes(4, "big") + b"\x08\x06\0\0\0"
import base64
b64 = base64.b64encode(png).decode()
for ans in ({"steps": [{"type": "model_output", "content": [{"type": "text", "text": "ok"}, {"type": "image", "mime_type": "image/png", "data": b64}]}]},
            {"candidates": [{"content": {"parts": [{"text": "ok"}, {"inlineData": {"mimeType": "image/png", "data": b64}}]}}], "usageMetadata": {"promptTokenCount": 3}}):
    data, mime, said, _ = I.picture_of(ans)
    if data != png or mime != "image/png" or said != "ok" or I.png_size(data) != (64, 36, True):
        bad.append(f"picture_of: {list(ans)}")
try:
    I.picture_of({"status": "failed", "steps": [], "errors": [{"message": "the request was blocked"}]}); bad.append("a blocked answer gave a picture")
except I.Failed as x:
    if "blocked" not in str(x):
        bad.append(f"blocked: {x}")
if fetch.scrub("key AQ.Ab12Cd34Ef56 and Cd34Ef56", {"x-goog-api-key": "AQ.Ab12Cd34Ef56"}).count("…") < 2 or "Cd34E" in fetch.scrub("Cd34Ef56", {"k": "AQ.Ab12Cd34Ef56"}):
    bad.append("scrub leaves a key's characters")
try:
    fetch.post_json("http://example.org/x", {}, secret={"k": "v"}); bad.append("a key went out over http")
except fetch.FetchError:
    pass
print("\n".join(bad)); sys.exit(1 if bad else 0)

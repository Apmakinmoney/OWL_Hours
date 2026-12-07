"""Weekly COT summary written by a LOCAL model through Ollama (runs on your computer, no Claude usage).

Usage:  python ollama_summary.py            (uses model "llama3.1:8b"; change with --model)
Needs:  Ollama installed and running (https://ollama.com), and the model pulled once:  ollama pull llama3.1:8b

The model only WRITES words about numbers this engine already calculated from official CFTC data. It is told not to add
numbers of its own; every figure in its input comes from data/cot_latest.json. Output: data/summary_<date>.md
"""
import argparse, json, os, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="llama3.1:8b")
    ap.add_argument("--host", default="http://localhost:11434")
    a = ap.parse_args()
    latest = json.load(open(os.path.join(HERE, "data", "cot_latest.json")))
    facts = [{k: s.get(k) for k in ("market", "direction", "classification", "evidence_score", "cot_report_date",
                                    "positioning_evidence", "technical_evidence", "conflicting_evidence", "invalidation")}
             for s in latest["signals"]]
    prompt = ("You are a futures positioning analyst. Using ONLY the facts below (CFTC Commitments of Traders data), write a "
              "short weekly brief for a trader: one line per market (direction, why, what would invalidate it), then 2 lines on "
              "what fast money (Managed Money / Leveraged Funds) vs slow money (Producer/Merchant / Asset Managers) is doing. "
              "Do not invent any number, price or event that is not in the facts. Say 'COT data is as of Tuesday' once. "
              "Evidence scores are not probabilities.\n\nFACTS:\n" + json.dumps(facts, indent=1))
    req = urllib.request.Request(a.host + "/api/generate", data=json.dumps({"model": a.model, "prompt": prompt, "stream": False}).encode(),
                                 headers={"Content-Type": "application/json"})
    text = json.loads(urllib.request.urlopen(req, timeout=600).read())["response"]
    date = facts[0]["cot_report_date"] if facts else "latest"
    out = os.path.join(HERE, "data", f"summary_{date}.md")
    open(out, "w").write(f"# ARCOS COT weekly brief (report {date})\n\n_Written locally by {a.model} via Ollama from official CFTC data. Not advice._\n\n{text}\n")
    print(text)
    print(f"\nSaved {out}")


if __name__ == "__main__":
    main()

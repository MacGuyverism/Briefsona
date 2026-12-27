"""Isolated synthetic Briefsona Realtime smoke test. Never publishes to Supabase.

Uses the current radio_audio rendering path without modifying its default provider.
The six short samples are fictional and contain no user data.
"""
import base64
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
import uuid

from websockets.sync.client import connect

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from radio_audio import presenters, render_episode, validate_chapters

MODEL = "gpt-realtime-2.1-mini"
VOICE_MAP = {"nova": "marin", "onyx": "cedar", "ash": "ash",
             "coral": "coral", "echo": "echo", "shimmer": "shimmer"}
SAMPLES = [
    ("Opening headlines", "This is an artificial intelligence voice test. I am Samantha Brooks. On January six, the fictional edition has four stories to share."),
    ("Northern Rhode Island", "I am Emily Sullivan. In this fictional local update, the library opened at nine and counted seven visitors. No actual news is being reported."),
    ("United States", "I am Michael Reynolds. Our fictional national survey counted twenty four responses, including twelve from the test group. The figures are for this sound check only."),
    ("World", "I am Daniel Mercer. In our fictional international report, a research team visited three cities and returned on Tuesday. This is a narration test."),
    ("Business and markets", "I am Victoria Bennett. The fictional market report shows a change of five percent and a price of eighteen dollars. These are not real market figures."),
    ("Science and technology", "I am Alex Morgan. A fictional observatory recorded seventeen signals over two nights. The experiment is a sound check, not a scientific finding."),
]
REPLACEMENTS = {"twenty four": "24", "twenty-four": "24", "seventeen": "17", "eighteen": "18",
                "twelve": "12", "nine": "9", "seven": "7", "six": "6", "five": "5",
                "four": "4", "three": "3", "two": "2"}
def canonical(s):
    s = s.lower().replace("‐", "-").replace("–", "-")
    s = re.sub(r"\b(?:january 6th|january sixth)\b", "january 6",s)
    for a,b in sorted(REPLACEMENTS.items(),key=lambda x:-len(x[0])):
        s = re.sub(r"\b"+a+r"\b",b,s)
    s = s.replace("%"," percent").replace("$18","18 dollars")
    s = re.sub(r"[^a-z0-9 ]", " ", s)
    return " ".join(s.split())

def send(ws, **event):
    ws.send(json.dumps(event))

def receive(ws, deadline):
    remaining = deadline-time.monotonic()
    if remaining <= 0:
        raise TimeoutError("Realtime response deadline")
    e=json.loads(ws.recv(timeout=remaining))
    if e.get("type")=="error":
        err=e.get("error") or {}
        # No raw error body or session config is logged.
        raise RuntimeError("Realtime server error: "+str(err.get("code") or err.get("type") or "unknown"))
    return e

def speak(payload, key):
    voice=VOICE_MAP[payload["voice"]]
    pcm=bytearray()
    transcripts=[]
    response_id=None
    deadline=time.monotonic()+100
    with connect("wss://api.openai.com/v1/realtime?model="+MODEL,
                 additional_headers={"Authorization": "Bearer "+key},
                 open_timeout=15,close_timeout=3,max_size=4_000_000) as ws:
        send(ws,type="session.update",session={
            "type":"realtime",
            "instructions":"Read only the user's supplied text aloud verbatim. Do not paraphrase, add commentary, omit words, or change names or numbers. "+payload["instructions"],
            "output_modalities":["audio"],
            "audio":{"input":{"turn_detection":None},"output":{"voice":voice,
                "format":{"type":"audio/pcm","rate":24000},"speed":payload.get("speed",1.0)}}})
        while True:
            e=receive(ws,deadline)
            if e.get("type")=="session.updated":
                actual=(e.get("session",{}).get("audio",{}).get("output",{}))
                if actual.get("voice")!=voice or actual.get("format",{}).get("rate")!=24000:
                    raise RuntimeError("Unexpected effective voice or output format")
                break
        send(ws,type="conversation.item.create",item={"type":"message","role":"user",
            "content":[{"type":"input_text","text":payload["input"]}]})
        send(ws,type="response.create",response={"output_modalities":["audio"],"max_output_tokens":1600})
        while True:
            e=receive(ws,deadline)
            t=e.get("type")
            if t=="response.created":
                if response_id is not None:
                    raise RuntimeError("Unexpected extra response")
                response_id=e["response"]["id"]
            elif t=="response.output_audio.delta":
                if not response_id or e.get("response_id")!=response_id:
                    raise RuntimeError("Audio response ID mismatch")
                pcm.extend(base64.b64decode(e["delta"],validate=True))
                if len(pcm)>24_000*2*60:
                    raise RuntimeError("Exceeded one-minute sample limit")
            elif t=="response.output_audio_transcript.done":
                if e.get("response_id")!=response_id:
                    raise RuntimeError("Transcript response ID mismatch")
                transcripts.append(e["transcript"])
            elif t=="response.done":
                response=e["response"]
                if response.get("id")!=response_id or response.get("status")!="completed":
                    raise RuntimeError("Realtime response was not completed")
                usage=response.get("usage") or {}
                if not pcm or len(pcm)%2 or not transcripts:
                    raise RuntimeError("Incomplete PCM or transcript")
                break
    transcript=" ".join(transcripts)
    result=subprocess.run(["ffmpeg","-hide_banner","-loglevel","error","-f","s16le",
        "-ar","24000","-ac","1","-i","pipe:0","-codec:a","libmp3lame","-b:a","64k",
        "-f","mp3","pipe:1"],input=bytes(pcm),capture_output=True,check=True)
    return result.stdout,{"voice":voice,"expected":payload["input"],"transcript":transcript,
        "matches":canonical(transcript)==canonical(payload["input"]),
        "pcm_seconds":len(pcm)/48000,"usage":usage}

def estimate_cost(usage):
    # Public standard rates, 2026-12-27. Cached input details, if supplied, replace ordinary input.
    ins=usage.get("input_token_details") or {}; outs=usage.get("output_token_details") or {}
    cached=ins.get("cached_tokens_details") or {}
    if not ins or not outs: return None
    text=ins.get("text_tokens",0); audio=ins.get("audio_tokens",0)
    ct=cached.get("text_tokens",0); ca=cached.get("audio_tokens",0)
    if ins.get("cached_tokens",0) and not cached: return None
    return ((text-ct)*.60+ct*.06+(audio-ca)*10+ca*.30+
             outs.get("text_tokens",0)*2.40+outs.get("audio_tokens",0)*20)/1_000_000

def transcribe(mp3, key):
    boundary="Briefsona"+uuid.uuid4().hex
    prefix=f"--{boundary}\r\nContent-Disposition: form-data; name=\"model\"\r\n\r\ngpt-transcribe\r\n".encode()
    file_header=f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"test.mp3\"\r\nContent-Type: audio/mpeg\r\n\r\n".encode()
    body=prefix+file_header+mp3.read_bytes()+f"\r\n--{boundary}--\r\n".encode()
    req=urllib.request.Request("https://api.openai.com/v1/audio/transcriptions",data=body,
      headers={"Authorization":"Bearer "+key,"Content-Type":"multipart/form-data; boundary="+boundary})
    try:
        with urllib.request.urlopen(req,timeout=120) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        raise RuntimeError("Independent transcription HTTP "+str(e.code)) from None

def main():
    key=os.environ.get("OPENAI_API_KEY")
    if not key: raise RuntimeError("Missing authorized preview workflow key")
    out=Path("realtime-test-output"); out.mkdir(exist_ok=False)
    results=[]
    def adapter(endpoint,payload):
        if endpoint!="audio/speech":
            raise RuntimeError("Unexpected application audio request")
        raw,res=speak(payload,key)
        res["estimated_cost_usd"]=estimate_cost(res["usage"])
        results.append(res)
        (out/"realtime-results.json").write_text(json.dumps(results,indent=2))
        print("Sample:",res["voice"],"seconds:",round(res["pcm_seconds"],2),
              "transcript_match:",res["matches"],"estimated_usd:",res["estimated_cost_usd"],flush=True)
        return raw
    final=out/"preview-test.mp3"
    duration=render_episode(SAMPLES,out,final,adapter,station_cues=[None]*len(SAMPLES),maximum_seconds=180)
    meta=validate_chapters(final)
    subprocess.run(["ffmpeg","-v","error","-i",str(final),"-f","null","-"],check=True)
    independent=transcribe(final,key)
    expected=" ".join(v for _,v in SAMPLES)
    comparison=canonical(independent.get("text",""))==canonical(expected)
    bill=[r["estimated_cost_usd"] for r in results]
    cost=sum(bill) if all(x is not None for x in bill) else None
    summary={"model":MODEL,"voice_map":VOICE_MAP,"spoken_samples":len(results),
        "all_realtime_transcripts_match":all(r["matches"] for r in results),
        "independent_transcript_matches":comparison,"expected":expected,
        "independent_transcript":independent.get("text"),"independent_usage":independent.get("usage"),
        "chapters_validated":len(meta["chapters"]),"duration_seconds":duration,
        "realtime_estimated_cost_usd":cost,"realtime_cost_per_audio_minute":cost*60/duration if cost is not None else None,
        "authenticated_app_playback":"not tested; isolated local render only"}
    (out/"summary.json").write_text(json.dumps(summary,indent=2))
    print(json.dumps(summary,indent=2),flush=True)
    if len(results)!=6 or len(meta["chapters"])!=6 or not comparison or not all(r["matches"] for r in results):
        raise RuntimeError("Narration fidelity acceptance not met")

if __name__=="__main__":
    try:
        main()
    except Exception as e:
        # Only explicitly sanitized RuntimeError strings emitted above are reported.
        # Do not print HTTP/WS exception objects, which may contain request metadata.
        print("Test failed:",str(e) if isinstance(e,RuntimeError) else type(e).__name__,file=sys.stderr)
        sys.exit(1)

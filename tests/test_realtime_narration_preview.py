import base64
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import realtime_narration_preview as test
from radio_audio import render_episode, validate_chapters

def events(status="completed",with_audio=True):
    t=[{"type":"session.created"},{"type":"session.updated","session":{"audio":{"output":{"voice":"marin","format":{"type":"audio/pcm","rate":24000}}}}},
       {"type":"response.created","response":{"id":"r1"}}]
    if with_audio:
        t.append({"type":"response.output_audio.delta","response_id":"r1","delta":base64.b64encode(b"\0"*48000).decode()})
    t.extend([{"type":"response.output_audio_transcript.done","response_id":"r1","transcript":"This is a test."},
              {"type":"response.done","response":{"id":"r1","status":status,"usage":{"input_token_details":{"text_tokens":50,"audio_tokens":0},"output_token_details":{"text_tokens":5,"audio_tokens":50}}}}])
    return t

class FakeSocket:
    def __init__(self,ev):self.ev=iter(ev);self.sent=[]
    def __enter__(self):return self
    def __exit__(self,*args):pass
    def send(self,s):self.sent.append(json.loads(s))
    def recv(self,timeout):return json.dumps(next(self.ev))

class Tests(unittest.TestCase):
    payload={"voice":"nova","input":"This is a test.","instructions":"natural","speed":1.0}
    def test_completed(self):
        s=FakeSocket(events())
        with patch.object(test,"connect",return_value=s):
            mp3,r=test.speak(self.payload,"fake")
        self.assertTrue(mp3 and r["matches"])
        self.assertEqual(r["voice"],"marin")
        self.assertEqual([e["type"] for e in s.sent],["session.update","conversation.item.create","response.create"])
        self.assertGreater(test.estimate_cost(r["usage"]),0)
    def test_failed(self):
        with patch.object(test,"connect",return_value=FakeSocket(events("incomplete"))):
            with self.assertRaises(RuntimeError):
                test.speak(self.payload,"fake")
    def test_no_audio(self):
        with patch.object(test,"connect",return_value=FakeSocket(events(with_audio=False))):
            with self.assertRaises(RuntimeError):
                test.speak(self.payload,"fake")
    def test_compare(self):
        self.assertEqual(test.canonical("January six, twenty-four, five percent, eighteen dollars"),
                         test.canonical("January 6, 24, 5%, $18"))
        self.assertNotEqual(test.canonical("seventeen"),test.canonical("seventy"))
    def test_existing_renderer(self):
        # One nonmusical test tone per section. No API call.
        data=subprocess.check_output(["ffmpeg","-v","error","-f","lavfi","-i","sine=frequency=500:sample_rate=24000",
             "-t","1","-c:a","libmp3lame","-f","mp3","pipe:1"])
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp); final=out/"test.mp3"
            render_episode(test.SAMPLES,out,final,lambda e,p:data,station_cues=[None]*6,maximum_seconds=180)
            self.assertEqual(len(validate_chapters(final)["chapters"]),6)
            subprocess.run(["ffmpeg","-v","error","-i",str(final),"-f","null","-"],check=True)

if __name__=="__main__": unittest.main()

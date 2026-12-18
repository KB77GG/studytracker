"""Local Mac only: fresh archive and Chrome profile, synthetic data, no production access.

Run in a git checkout with the W5 commits, via the project's venv. --direct is a
separate diagnostic for CDP standalone launch, not a simulation of a Dock click.
"""

import argparse
import os
import subprocess
import sys
import tempfile
from pathlib import Path

HEAD = "5359d30684f93561e55c3f60358030ee342244c3"
J = Path("docs/reviews/student-practice-w5-20261218")
EXTRA = """        from models import StudentSavedWord, StudentProfile, MockExam, MockExamSession, db
        with app.app_context():
            person=StudentProfile.query.filter_by(user_id=ids["a"]).one()
            db.session.add(StudentSavedWord(student_id=ids["a"], word_display="island", word_norm="island", translation="岛屿"))
            exam=MockExam(name="M2 synthetic exam",listening_test_id="fixture-listen",reading_test_id="fixture-read",pincode="TST00")
            db.session.add(exam)
            db.session.flush()
            db.session.add(MockExamSession(exam_id=exam.id,student_name=person.full_name,student_profile_id=person.id, access_token=secrets.token_urlsafe(22)))
            db.session.commit()
"""
MOBILE = """            elif cmd == "decode":
                # Only generated loopback fixture frames ever enter this in-memory bridge.
                import base64
                import cv2
                import numpy as np
                image = cv2.imdecode(np.frombuffer(base64.b64decode(message["image"], validate=True), dtype=np.uint8), cv2.IMREAD_GRAYSCALE)
                image = cv2.copyMakeBorder(image, 30,30,30,30,cv2.BORDER_CONSTANT, value=255)
                reader = cv2.QRCodeDetector()
                read_value = ""
                for scale in (1, 2, 3):
                    frame = cv2.resize(image,None,fx=scale,fy=scale,interpolation=cv2.INTER_NEAREST)
                    read_value, _, _ = reader.detectAndDecode(frame)
                    if read_value:
                        break
                vision = subprocess.run([str(ROOT / "localqr")],
                    input=base64.b64decode(message["image"],validate=True),
                    capture_output=True, timeout=6)
                apple = vision.stdout.decode() if vision.returncode == 0 else ""
                if apple and read_value and apple != read_value:
                    raise ValueError("inconsistent local decodes")
                response = dict(result=apple or read_value, cv=bool(read_value), apple=bool(apple))
            elif cmd == "mini":
                assert message["action"] in {"scan","cancel","confirm"}
                reply = app.test_client().post("/api/practice/qr-login/"+message["action"],
                    json=message["data"], headers=phone.bearer("a"))
                response = {"statusCode":reply.status_code, "data":reply.get_json()}
"""
CONTROL = """
        @app.get("/m2-control/")
        def m2_control():
            return '<!doctype html><html><head><title>Local window check</title><link rel="manifest" href="/m2-control/manifest.webmanifest"></head><body><h1>Local window check</h1></body></html>'

        @app.get("/m2-control/manifest.webmanifest")
        def m2_manifest():
            return dict(id="/m2-control/", start_url="/m2-control/", display="standalone", scope="/m2-control/", name="M2 isolated control",short_name="M2 control",icons=[dict(src=f"/static/brand/practice-{n}.png", sizes=f"{n}x{n}",type="image/png") for n in (192,512)])
"""


def prepare(root, direct):
    folder = root / J
    js = (folder / "browser.cjs").read_text()
    orig = "await realInstall();await appWindow(home);"
    assert js.count(orig) == 1
    js = js.replace(orig, "await directProbe(home);" if direct else "await m2(home);")
    js = js.replace(
        "headless:true, baseURL:boot.origin", "headless:false, timeout:18000, baseURL:boot.origin"
    )
    js = js.replace(
        "channel:'chrome',args:[", "channel:'chrome',args:['--no-default-browser-check',"
    )
    (folder / "m2.cjs").write_text(js + "\n" + Path(__file__).with_suffix(".cjs").read_text())
    source = (folder / "run.py").read_text().replace('"browser.cjs"', '"m2.cjs"')
    # Keep the exact private app, macOS sandbox and temp profile. Only one synthetic
    # student is eligible. Decode the pixels instead of recording generated nonces.
    left = source.index("        from services import practice_qr_login as qr")
    right = source.index("        # Server-side HTML revision", left)
    source = (
        source[:left]
        + EXTRA
        + '        phone = fixture["Controller"](app, ids, [])\n'
        + source[right:]
    )
    left = source.index('            else:\n                assert cmd == "phone"')
    right = source.index("            print(json.dumps(response)", left)
    source = (
        source[:left]
        + MOBILE
        + '            else:\n                raise ValueError("unknown test action")\n'
        + source[right:]
    )
    if direct:
        source = source.replace(
            "        server = stack.enter_context(",
            CONTROL + "\n        server = stack.enter_context(",
        )
    source = source.replace('message.get("users", "ab")', 'message.get("users", "a")')
    assert "sandbox-exec" in source and "loopback_only" in source and "remember" not in source
    (folder / "m2.py").write_text(source)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--direct", action="store_true")
    args = parser.parse_args()
    if sys.platform != "darwin" or not __debug__:
        raise SystemExit("Use macOS and Python with assertions")
    modules = Path(
        os.environ.get(
            "NODE_PATH",
            Path.cwd() / "node_modules",
        )
    )
    env = dict(
        PATH=os.environ["PATH"],
        HOME=str(Path.home()),
        LANG="en_US.UTF-8",
        TZ="UTC",
        NODE_PATH=str(modules),
    )
    with tempfile.TemporaryDirectory(prefix="w5-m2-") as folder:
        root = Path(folder)
        with subprocess.Popen(["git", "archive", HEAD], stdout=subprocess.PIPE) as arch:
            subprocess.run(["tar", "-xf", "-", "-C", str(root)], stdin=arch.stdout, check=True)
            if arch.wait() != 0:
                raise SystemExit("archive failed")
        if (root / ".env").exists() or (root / "app.db").exists():
            raise SystemExit("unexpected configuration in archive")
        prepare(root, args.direct)
        src = root / "localqr.m"
        src.write_text("""#import <Foundation/Foundation.h>
#import <Vision/Vision.h>
int main(void) {
  @autoreleasepool {
    NSData *data = [[NSFileHandle fileHandleWithStandardInput] readDataToEndOfFile];
    VNImageRequestHandler *handler = [[VNImageRequestHandler alloc] initWithData:data options:@{}];
    VNDetectBarcodesRequest *request = [VNDetectBarcodesRequest new];
    request.symbologies = @[VNBarcodeSymbologyQR];
    NSError *error = nil;
    if (![handler performRequests:@[request] error:&error] || request.results.count != 1) return 1;
    VNBarcodeObservation *result = [request.results firstObject];
    if (!result.payloadStringValue.length) return 1;
    [[NSFileHandle fileHandleWithStandardOutput] writeData:[result.payloadStringValue dataUsingEncoding:NSUTF8StringEncoding]];
    return 0;
  }
}""")
        subprocess.run(
            [
                "/usr/bin/clang",
                "-fobjc-arc",
                "-framework",
                "Vision",
                "-framework",
                "Foundation",
                "-fmodules-cache-path=" + str(root / "ModuleCache"),
                str(src),
                "-o",
                str(root / "localqr"),
            ],
            check=True,
            env=env,
        )
        result = subprocess.run(
            [sys.executable, "-B", str(J / "m2.py"), "install"],
            cwd=root,
            env=env,
            capture_output=True,
            text=True,
        )
        # Avoid returning raw browser errors or paths that could contain fixture data.
        for line in result.stderr.splitlines():
            if line.startswith(
                (
                    "chrome ",
                    "OK:",
                    "PASS",
                    "window ",
                    "control ",
                    "direct ",
                    "temporary native bundles",
                    "launch acknowledged",
                    "Chrome installability",
                )
            ):
                print(line)
        if result.returncode:
            raise SystemExit(
                "Direct launch not verified" if args.direct else "Local M2 run incomplete"
            )


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Generate a custom-tap bootstrap formula using a published source SHA-256."""
import argparse
import re

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("version")
parser.add_argument("sha256")
args = parser.parse_args()
if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", args.version) or not re.fullmatch(r"[0-9a-f]{64}", args.sha256):
    parser.error("Supply the published version and its source archive SHA-256.")
print(f'''class Openpilot < Formula
  desc "Local-first AI computer agent installer"
  homepage "https://github.com/daniloscimone/openpilot"
  url "https://github.com/daniloscimone/openpilot/releases/download/v{args.version}/openpilot-source-{args.version}.tar.gz"
  sha256 "{args.sha256}"
  version "{args.version}"
  license "Apache-2.0"
  depends_on "python@3.12"

  def install
    libexec.install "scripts/bootstrap.py"
    (bin/"openpilot-install").write <<~SH
      #!/bin/sh
      exec "#{{Formula["python@3.12"].opt_bin}}/python3.12" "#{{libexec}}/bootstrap.py" "$@"
    SH
  end

  test do
    assert_match "--tag", shell_output("#{{bin}}/openpilot-install --help")
  end
end''')

"""Turns a proved crate's `.rt` source into plain Rust, by leaving out its contracts, so that
rustc can compile the same code. It prints the result. Usage: erase.py FILE.rt

Every contract in this project is on lines of its own, which is all that this handles.
"""

import re
import sys

GHOST = re.compile(r"\s*(ensures|requires)\b.*\{.*\}$|\s*pub ghost .*,$|ghost \{.*\};$|#!\[(targets\(.*\)|total)\]$")

kept = [line for line in open(sys.argv[1], encoding="utf-8").read().split("\n") if not GHOST.match(line)]
text = "\n".join(kept)
# What is left must have none of Rattle's words or symbols outside comments.
code = re.sub(r"//.*", "", text)
if re.search(r"\b(ensures|requires|ghost)\b|[^\x00-\x7f]", code):
    sys.exit(f"{sys.argv[1]}: a contract is left")
print(text, end="")

import subprocess
import operator

def run_cmd(cmd):
    result = subprocess.run(cmd, shell=True, capture_output=True, text=True)
    return result.stdout.splitlines()

print("Fetching all git objects...")
objects = run_cmd("git rev-list --objects --all")

# format: hash filename
obj_map = {}
for line in objects:
    parts = line.split(maxsplit=1)
    if len(parts) == 2:
        obj_map[parts[0]] = parts[1]
    elif len(parts) == 1:
        obj_map[parts[0]] = ""

print("Running cat-file batch-check...")
p = subprocess.Popen(["git", "cat-file", "--batch-check=%(objecttype) %(objectname) %(objectsize)"], 
                     stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)

hashes = "\n".join(obj_map.keys()) + "\n"
out, _ = p.communicate(input=hashes)

blob_sizes = []
for line in out.splitlines():
    parts = line.split()
    if len(parts) >= 3 and parts[0] == "blob":
        h = parts[1]
        size = int(parts[2])
        blob_sizes.append((h, size, obj_map.get(h, "")))

blob_sizes.sort(key=operator.itemgetter(1), reverse=True)

print("\n--- Top 50 Largest Objects ---")
for i, (h, size, name) in enumerate(blob_sizes[:50]):
    print(f"{i+1:2d}. {size / (1024*1024):.2f} MB | {h} | {name}")

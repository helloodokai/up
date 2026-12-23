<p align="center"><img src="icon.png" width="128" alt="up"></p>

# up

The best local model for this machine, always. One click gets it, and `up` looks after it. It picks the best model for the machine, downloads it, runs it, and keeps
one copy for every app, and says when a better one is out. Apps talk to an ordinary OpenAI-compatible address on 127.0.0.1 and never name a model.

An [Odokai](https://odok.ai) service, written in [Vow](https://github.com/helloodokai/vow). `up` is a working name.
Macs with Apple silicon only, for now.

It takes decisions away and never adds one. So no lists of models, no settings, no chat, and one main model
at a time, with a small one for embeddings. A feature that would give people something to choose stays out.

## For apps

```
up status          not_installed | downloading | starting | ready | stopped | failed
up plan            this machine, the model picked, download size, free disk
up install --yes   one line of progress at a time, ending with the address
up start | stop
up check           better | current: is there a better model for this machine?
up replace MODEL   get the better one; the old one stays on until the new one has answered
up later MODEL     ask again in two weeks
up skip MODEL      never offer this one again
```

Show the person `up plan` and get a yes before `up install --yes`. Every answer is JSON, one object to a
line; the exit code is 0 when it worked. When it is ready:

```json
{"state":"ready","base_url":"http://127.0.0.1:PORT/v1","embeddings_url":"http://127.0.0.1:PORT2/v1","model":"MODEL","name":"NAME","vision":true,"tokens_per_sec":41.2,"slow":false,"asleep":false,"upgrade":{"state":""}}
```

That is all a local AI app needs: chat and pictures at `base_url`, and embeddings for search over a person's own
files at `embeddings_url`. Any OpenAI client works, with any text as the key and the model name.

```python
status = json.loads(subprocess.check_output(["up", "status"]))
chat = OpenAI(base_url=status["base_url"], api_key="local")
search = OpenAI(base_url=status["embeddings_url"], api_key="local")
```

When it is `stopped`, `why` says so if the person did not turn it off themselves. `upgrade` has the progress of a
`replace`. Replacing never changes the embedding model, so an index an app has saved stays good.

The ports change each time it starts, so ask `up status` rather than keeping one. It does not come back by
itself after a restart: call `up start`, which needs no internet. A second app calling `install` while one is
running gets the same progress and the same answer.

### The button and the screen

`kit/up.js` is one file with nothing else to install. It gives a page `<up-button>`, which opens the screen, and
`<up-panel>`, the screen itself. Give either a `bridge` that runs `up` and returns its last line:

```js
document.querySelector("up-button").bridge = {
  plan: () => runUp("plan"), status: () => runUp("status"), stop: () => runUp("stop"),
  install: () => startUp("install --yes"), start: () => startUp("start"),
  replace: (model) => startUp(`replace ${model}`),                           // these three should not wait
  check: () => runUp("check"), later: (model) => runUp(`later ${model}`), skip: (model) => runUp(`skip ${model}`),
};
```

It follows light and dark. `--up-ground`, `--up-ink`, `--up-soft` and `--up-accent` change its colours, and it sends
`up-ready` when the model is. `kit/states.html` shows every state.

## In the menu bar

Up.app (`window/up`) is `up` for a person: a menu bar icon with the same screen under it. The icon is dim when the
model is off, fills as one downloads, is solid when it is on, and has a dot when a better one is out. It can open at
login, which does not load the model. Quit only takes the icon away: other apps may be using the model.
If the menu bar is too full to show the icon, open Up again and it comes up as a window.

## How it works

- **The list** (`docs/models.json`) names every file with its size and SHA-256, and the llama.cpp build. It must
  be signed by the key in `trust.vow`, and an older list never replaces a newer one. Rules are read top to
  bottom, the first that fits wins, and its `ladder` is best quality first.
- **Choosing**: each model on the ladder is downloaded and timed until one reaches 30 tokens a second. If none
  does, the best that reaches 20 is kept, and failing that the fastest, marked `slow`.
- **Other apps come first**: a model is only picked if it leaves 18 GB for macOS, Chrome and two more apps (or half
  the memory, on smaller Macs), and only loaded if macOS can find the room by squeezing what apps are not using.
- **It shares its memory**: ten seconds after an answer it lets go, so macOS can give that memory to other apps, and the
  next question takes it back in under half a second. After 5 minutes unused it unloads, and loads again when asked.
- **It steps aside**: a small guard looks every 2 seconds, and unloads the model if macOS says memory is critical or
  apps keep having to fetch their own memory back from disk.
- **Better models**: `check` reads the signed list and offers the best one above the one installed. Nothing downloads
  before a yes. The swap waits for a quiet moment, and a new model that is slow or broken gives the old one back.
- **It cleans up**: the old model goes once the new one has answered, and `check` clears away half-finished downloads
  of models turned down and old copies of llama.cpp.
- **Downloads** carry on where they stopped, and are thrown away if the hash is wrong. Files are kept under
  their hash, so models that share a file share one copy. 5 GB of disk is always left free.
- **Everything** lives in `~/.up` (`UP_HOME` moves it). It never touches another llama.cpp or Ollama.
- It listens on 127.0.0.1 only, and tells browsers not to let web pages read its answers.

## Work on it

```sh
git clone https://github.com/helloodokai/vow && git -C vow checkout "$(cat VOW_REF)"
VOWC=$PWD/vow/bin/vowc tests/run.sh
VOWC=$PWD/vow/bin/vowc ./build.sh     # dist/up and dist/Up.app
```

### The list

`research/run.sh` looks for better models. It scores every open model on four things: reasoning (Epoch AI), and chat,
images and coding (Arena, where people choose between two answers without knowing whose). It keeps those that read
images, may be used by anyone, and leave other apps their room on each Mac chip and PC graphics card. Then it puts the
best of those likely to reach 30 tokens a second on top. To replace a model, a new one must be clearly better overall
and not clearly worse at anything. When that changes the list, it opens one draft pull request with the evidence, and
keeps it up to date.

```sh
./approve-list.sh      # shows it, checks every file, asks, signs, merges
```

Approving needs the signing key, which is not in this repo or on GitHub. `up` reads the list straight
from `main` here, and ignores one that is not signed. Losing the key means every installed copy needs a new build to trust a new list. After a change by hand, run `./sign-list.sh`.

## Licence

[MIT](LICENSE). Models keep their own licences.

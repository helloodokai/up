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
up for APP NEED... what your app needs a model for: chat, writing, images, coding, agents or reasoning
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

Say what your app needs each time it starts, `up for volyme chat writing`, and the best model is the best one for that.
`up` weighs every app's needs the same, forgets an app it has not heard from in 60 days, and looks for a good
all-rounder when none has said. It never asks the person, and changes nothing by itself: a model that would now be
better is offered like any other, with what it is better at in `better_at`.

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
  be signed by the key in `trust.vow`, and an older list never replaces a newer one. It scores each model on six
  kinds of work, and says how much of it is read for each token. (`rules` are for copies of `up` from before that.)
- **Picking** (`pick.vow`): `up` works out which models leave other apps their room here, and how fast each would be
  from the speed of this machine's memory. Those likely to reach 30 tokens a second come first, best at what its apps
  need on top, but a clearly better model need only reach 20. It downloads and times them in that order until one is
  quick enough. If none is, the best that reaches 20 is kept, and failing that the fastest, marked `slow`.
- **Other apps come first**: a model is only picked if it leaves 18 GB for macOS, Chrome and two more apps (or half
  the memory, on smaller Macs), and only loaded if macOS can find the room by squeezing what apps are not using.
- **It shares its memory**: ten seconds after an answer it lets go, so macOS can give that memory to other apps, and the
  next question takes it back in under half a second. After 5 minutes unused it unloads, and loads again when asked.
- **It steps aside**: a small guard looks every 2 seconds, and unloads the model if macOS says memory is critical or
  apps keep having to fetch their own memory back from disk.
- **Better models**: `check` reads the signed list and offers a model only if it is clearly better at what the
  apps need, and not clearly worse at any of it. How fast the installed one really runs here corrects the guess for
  the others. Nothing downloads before a yes. The swap waits for a quiet moment, and a new model that is slow or
  broken gives the old one back.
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

`research/run.sh` looks for better models. It downloads none and runs none.

1. **Results** (`evidence.py`): Epoch AI's index for reasoning; Arena, where people choose between two answers without
   knowing whose, for chat, writing, images, coding and agents; Hugging Face's leaderboards; and the table each maker
   prints for its own model.
2. **Scores** (`estimate.py`): few models have taken every test, and small ones often only their maker's. What is
   missing is worked out from how the tests go together, with how sure that is, and a model gets the careful end of it.
   Every time, it hides scores it knows and works them out again, and the report says how close it came.
3. **Speed** (`gguf.py`): the start of each model file says what is read for each token: a few of many experts, some
   layers three times, big tables hardly at all. `pick.vow` turns that into tokens a second. Its examples hold it to
   within a third of published results: [llama.cpp's own for Macs](https://github.com/ggml-org/llama.cpp/discussions/4167),
   [SharpAI](https://www.sharpai.org/benchmark/), [llama-tq](https://llama-tq.com/docs/benchmarks) and
   [llamaperf](https://llamaperf.com).
4. **Picks** (`picker.py`): it asks `up` itself what each Mac and PC would get, for every kind of app. When that
   changes, it opens one draft pull request with the best model for each machine, how sure it is and why, and keeps it
   up to date.

It only takes models that read images and that anyone may use. The report also names new models still waiting for
results, and tests that makers have started using and we have not: add those to `TESTS` in `evidence.py`.

```sh
./approve-list.sh      # shows it, checks every file, asks, signs, merges
```

Approving needs the signing key, which is not in this repo or on GitHub. `up` reads the list straight
from `main` here, and ignores one that is not signed. Losing the key means every installed copy needs a new build to trust a new list. After a change by hand, run `./sign-list.sh`.

## Licence

[MIT](LICENSE). Models keep their own licences.

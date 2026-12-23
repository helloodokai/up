# up

One click to a local model. `up` picks the best model for the machine, downloads it, runs it, and keeps
one copy for every app. Apps talk to an ordinary OpenAI-compatible address on 127.0.0.1 and never name a model.

An [Odokai](https://odok.ai) service, written in [Vow](https://github.com/helloodokai/vow). `up` is a working name.
Macs with Apple silicon only, for now.

## For apps

```
up status          not_installed | downloading | starting | ready | stopped | failed
up plan            this machine, the model picked, download size, free disk
up install --yes   one line of progress at a time, ending with the address
up start | stop
```

Show the person `up plan` and get a yes before `up install --yes`. Every answer is JSON, one object to a
line; the exit code is 0 when it worked. When it is ready:

```json
{"state":"ready","base_url":"http://127.0.0.1:PORT/v1","embeddings_url":"http://127.0.0.1:PORT2/v1","model":"MODEL","vision":true,"tokens_per_sec":41.2,"slow":false}
```

The ports change each time it starts, so ask `up status` rather than keeping one. It does not come back by
itself after a restart: call `up start`, which needs no internet. A second app calling `install` while one is
running gets the same progress and the same answer.

### The button and the screen

`kit/up.js` is one file with nothing else to install. It gives a page `<up-button>`, which opens the screen, and
`<up-panel>`, the screen itself. Give either a `bridge` that runs `up` and returns its last line:

```js
document.querySelector("up-button").bridge = {
  plan: () => runUp("plan"), status: () => runUp("status"), stop: () => runUp("stop"),
  install: () => startUp("install --yes"), start: () => startUp("start"),   // these two should not wait
};
```

It follows light and dark. `--up-ground`, `--up-ink`, `--up-soft` and `--up-accent` change its colours, and it sends
`up-ready` when the model is. `window/up` is a whole app made this way, and `kit/states.html` shows every state.

## How it works

- **The list** (`docs/models.json`) names every file with its size and SHA-256, and the llama.cpp build. It must
  be signed by the key in `trust.vow`, and an older list never replaces a newer one. Rules are read top to
  bottom, the first that fits wins, and its `ladder` is best quality first.
- **Choosing**: each model on the ladder is downloaded and timed until one reaches 30 tokens a second. If none
  does, the best that reaches 20 is kept, and failing that the fastest, marked `slow`.
- **Other apps come first**: a model is only picked if it leaves 18 GB for macOS, Chrome and two more apps (or half
  the memory, on smaller Macs), and only loaded if there is room for it right now without pushing them into swap. After 5 minutes unused it gives its
  memory back, and loads again by itself at the next question, whether or not there is room by then.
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

After changing `docs/models.json`, set `issued` to today and run `./sign-list.sh`. It needs the signing key,
which is not in this repo. Losing that key means every installed copy needs a new build to trust a new list.

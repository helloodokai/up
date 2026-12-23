// The window and the menu bar item show the same screen, with the same program behind it.
document.querySelector("up-panel").bridge = {
  plan: () => vow.plan(), status: () => vow.status(), stop: () => vow.stop(), install: () => vow.install(), start: () => vow.start(),
  check: () => vow.check(), replace: (model) => vow.replace_with(model), later: (model) => vow.later(model), skip: (model) => vow.skip(model),
};

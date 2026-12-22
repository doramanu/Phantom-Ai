# Labelling guide

Labelling means writing down the correct answers by hand. Later, Phantom's three methods
are scored against your answers. If a model wrote the answers, the test would only show
that the model agrees with itself.

## Where to label

```bash
cd apps/api
uv run python -m evals.drift --ui
```

Then open <http://localhost:8765> and click the buttons. Every answer is saved at once,
and **Back** lets you change one. The terminal version (`--label`) still works; the keys
below are for it.

## How to decide

For each sentence ask one thing: **after this change, is the sentence still true?**

| Key | Meaning |
|---|---|
| `y` | Still true |
| `n` | Now wrong, or wrong in some cases |
| `s` | Not sure. It comes back next time |
| `r` | Show the change note again |
| `q` | Stop. Answers are already saved |

Three rules, so your answers stay consistent:

1. Judge the sentence, not the guide. A paragraph being deleted does not make the
   sentence wrong.
2. **Deprecated** means "still works, but will be removed later". A sentence saying
   something works stays true while it still works.
3. Use only the change note and its source link. If they do not settle it, press `s`.

## The changes in plain words

Do them in this order, easiest first.

| Case name | What the project is | What the change note is about | Words to know |
|---|---|---|---|
| `httpx-redirects` | HTTPX sends web requests from Python | How redirects are handled | **Redirect**: a server answers "go to this other address" |
| `httpx-default-encoding` | | How text is decoded | **Encoding**: the rule that turns bytes into letters. UTF-8 is the common one |
| `httpx-netrc-and-logging` | | Login files, logging and a few other things | **netrc**: a file holding saved logins. **Log**: the program's diary. **Environment variable**: a setting given from outside the program |
| `pydantic-partial-json` | Pydantic checks that data has the right shape | A new way to check unfinished JSON | **JSON**: a common text format for data. **Partial**: not finished yet |
| `uv-macos-directories` | uv installs Python packages | Which folders uv uses on a Mac | **XDG**: the Linux habit for folder places, such as `~/.cache`. **Cache**: saved copies, to avoid downloading again |
| `flask-env-deprecated` | Flask builds websites in Python | How development mode is switched on | **Debug mode**: shows detailed errors while you build |
| `flask-old-settings-removed` | | Old features are removed | **Signal**: a "something happened" message inside the program |
| `flask-server-name` | | Several updates, including one server setting | **Host**: the address a site answers on. **Cookie**: a small note the browser keeps |
| `click-flag-defaults` | Click builds command-line tools | Default values of options | **Flag**: an on/off option such as `--verbose`. **Default**: the value used when you give none |
| `click-deprecated-classes` | | Some internal parts are renamed or retired | **Class**: a blueprint in code. **Subclass**: a blueprint built on another |
| `pytest-warnings-now-errors` | pytest runs tests | Some warnings now stop the run | **Warning**: a complaint, the program continues. **Error**: it stops. **nose**: an older test tool |
| `pytest-collection-order` | | How pytest finds and lists tests | **Collection**: finding the tests before running them |

## Be ready to explain it

**What is the research question?**
When software changes, can we find guide sentences that became wrong, including ones
whose own source text nobody edited?

**What are the three methods?**

| Method | What it does | Cost |
|---|---|---|
| `rescan` | Asks a model about every sentence | Highest |
| `cited` | Flags a sentence only if the text it quoted changed | No model |
| `search` | Starts from the new text, picks sentences sharing its words, asks about those | In between |

**What are recall and precision?**
Say 10 sentences are really wrong. A method flags 8 sentences and 6 of them are right.

- **Recall** = 6 / 10: how many of the real mistakes it found.
- **Precision** = 6 / 8: how many of its alarms were real.

**What is a hidden case?**
A sentence that is now wrong although the text it quoted did not change. `cited` cannot
see these, so this is where a better method has to earn its place.

**Why is a person the judge?**
The methods use a model. The answers have to come from somewhere else.

**What are the limits of this test?** Say these yourself before someone asks:

- Small: 12 changes and 93 sentences.
- Changes and sentences were picked by hand, not at random.
- The plain sentences were drafted with a model's help.
- One labeller. A second person labelling 20 of them would show how often two people
  agree.
- The `search` method only matches words so far, not meaning.

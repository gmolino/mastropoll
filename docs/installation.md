# MastroPoll: installation and first run

Steps needed before running the `mastropoll` command.

## Prerequisites

- **Git**, to get the repository.
- **Python**, in the version required by the project's `pyproject.toml`.
- **Poetry**, to manage the virtual environment and dependencies.

```bash
git clone <repository-url>
cd <repository-directory>
```

## 1. Install the `mastropoll` command

Install it as a **symbolic link** from the root of the repository, instead of copying the file. The script finds the project directory by following the link, so no path is hardcoded:

```bash
chmod +x mastropoll
sudo ln -s "$(pwd)/mastropoll" /usr/local/bin/mastropoll
```

Check that the shell finds it:

```bash
command -v mastropoll
```

If you move the repository, recreate the link (`sudo ln -sf "$(pwd)/mastropoll" /usr/local/bin/mastropoll`).

**Copying the script instead.** If you prefer `cp`, the script cannot locate the project by itself. Tell it where the repository is with the `MASTROPOLL_HOME` environment variable:

```bash
sudo cp mastropoll /usr/local/bin/mastropoll
echo 'export MASTROPOLL_HOME=/path/to/repository' >> ~/.bashrc
```

> The script changes to the project directory before running Poetry, so relative paths passed as arguments (for example `-o log.csv` or `-m map.yaml`) are resolved inside the repository, not in the directory where you run the command. Use absolute paths if you need files elsewhere.

## 2. Create the `.env` file

Create the file `src/core/.env` with the default fields:

```dotenv
NODE_SOURCE=
API_URL=

PGSQL_USER=
PGSQL_PASSWORD=
PGSQL_HOST=
PGSQL_PORT=
PGSQL_DATABASE=

DATA_TABLE=

SECRET_KEY=
```

Fill in the values you need. The meaning of each variable is described in the API section of [Mastro API Configuration](api_mastro.md), together with an example with sample values.

> **Empty port.** Depending on how the settings are defined, an empty `PGSQL_PORT=` can fail with `Input should be a valid integer`. Either set a value (`5432` is the PostgreSQL default), delete that line, or make the settings class ignore empty variables.

## 3. Install the dependencies

The script runs Poetry, so all the dependencies must be installed in the project's environment.

If Poetry is not installed yet:

```bash
pipx install poetry
```

Then, from the root of the repository:

```bash
poetry install
```

This creates the virtual environment and installs everything declared in `pyproject.toml`. If the project also has a dependency group for the documentation site, you can skip it:

```bash
poetry install --without docs
```

Check that it works running the help:

```bash
mastropoll --help
```

## Troubleshooting

| Symptom | Likely cause and fix |
|---|---|
| `mastropoll: command not found` | The script is not in a directory of your `PATH`, or it is not executable. Repeat step 1. |
| `main.py not found in ...` | The script was copied without setting `MASTROPOLL_HOME`. Use the symbolic link or set the variable (step 1). |
| `poetry: command not found` | Poetry is not installed or its directory is not in `PATH`. Install it as shown in step 3 and reopen the terminal. |
| `ModuleNotFoundError` | Dependencies are missing. Run `poetry install` from the repository root. |
| `Input should be a valid integer` | `PGSQL_PORT` is empty in the `.env`. See the note in step 2. |

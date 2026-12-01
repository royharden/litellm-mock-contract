# LiteLLM mock completion contract

An Open Source Impact study of LiteLLM’s local mock completion helper. Two fixed synthetic cases exercise an exact match and a mismatch. The report contains case IDs, classifications and counts. The test suite uses a stub for the missing-choice case and checks that invalid batches fail before any helper call.

The study calls the internal `litellm.main.mock_completion` helper in LiteLLM `1.106.5`. The launcher uses a disposable environment and a Linux seccomp filter. It probes that outbound connect and listener bind are denied before it invokes the helper. The runtime checks the version, two installed source hashes and the helper’s origin and signature.

## Run the study

Use Linux x86-64 with glibc 2.28 or later, Python 3.10, pip, and `libseccomp.so.2`. Dependency setup uses PyPI. The example and tests run offline.

```sh
set -eu
runtime=$(mktemp -d)
wheel=litellm-1.106.5-cp310-abi3-manylinux_2_28_x86_64.whl
url=https://files.pythonhosted.org/packages/2c/07/b3b5368722ad2178070be969bc9cd74c9819bfdb993840288989911bf9f6
curl --fail --location "$url/$wheel" --output "$runtime/$wheel"
printf '%s  %s\n' \
  9c8ebd30c4a5643207b8e9dade2680c540bbe17ca9543474d12147f6cd2f913f \
  "$runtime/$wheel" | sha256sum --check
python3 -m venv --without-pip "$runtime"
python3 -m pip --isolated --disable-pip-version-check install --no-cache-dir \
  --index-url https://pypi.org/simple --only-binary=:all: \
  --target "$runtime/lib/python3.10/site-packages" "$runtime/$wheel"
ln -s "$runtime" .linux-runtime
python3 -I sandbox.py probe
python3 -I sandbox.py test
python3 -I sandbox.py
```

Expected report

```json
{"cases":[{"id":"a","result":"match"},{"id":"b","result":"mismatch"}],"counts":{"match":1,"mismatch":1,"missing_choice":0}}
```

## Source and attribution

Prepared for Roy Harden’s Open Source Impact study OSI-27. The referenced LiteLLM release resolves to `2569eb88694ce148dea5f324f240f79d256af8ae`. The study depends on the LiteLLM SDK. Berri AI’s MIT terms apply to the SDK used here, and its enterprise tree has a separate license. [Pinned source](https://github.com/BerriAI/litellm/commit/2569eb88694ce148dea5f324f240f79d256af8ae) · [Upstream license](https://github.com/BerriAI/litellm/blob/2569eb88694ce148dea5f324f240f79d256af8ae/LICENSE) · [PyPI release](https://pypi.org/project/litellm/1.106.5/)

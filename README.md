# AI Video Generator Monorepo

React + Flask tabanli, prompt (ve opsiyonel image) ile video ureten, tum ciktilari `outputs/` altinda saklayan bir monorepo.

- Frontend: `apps/web` (React + Vite)
- Backend: `apps/api` (Flask REST)
- Ortak paket: `packages/shared`
- Model klasoru: `models/`
- Uretim ciktilari: `outputs/`
- Kalici gecmis: `apps/api/data/history.json` (file lock ile)

Her is benzersiz bir `jobId` (UUID v4) alir. Her job icin `outputs/<jobId>/` klasorune su dosyalar yazilir:

- `result.mp4`
- `params.json`
- `logs.txt`
- image yuklendi ise dosyanin kopyasi (ornek: `input.png`)

## 1) Gereksinimler

- Node.js: `>=20`
- pnpm: `>=9` (workspace yonetimi icin)
- Python: `>=3.9` (onerilen `3.10+`)
- pip + venv
- ffmpeg: onerilir (`imageio-ffmpeg` fallback olsa da sistem ffmpeg performans icin daha iyi)
- GPU: opsiyonel ama gercek modeller icin guclu sekilde onerilir

VRAM onerisi (yaklasik):

- `svd-img2vid`: minimum 12 GB, rahat kullanim icin 16 GB+
- `modelscope-t2v`: minimum 10-12 GB, rahat kullanim icin 16 GB+
- CPU modu desteklenir ama cok yavas olabilir.

## 2) Kurulum

### 2.1 Ortam degiskenleri

`.env.example` dosyasini `.env` olarak kopyalayin:

```bash
cp .env.example .env
```

Ornek degerler:

```env
MODELS_DIR=./models
OUTPUTS_DIR=./outputs
HISTORY_FILE=./apps/api/data/history.json
API_PORT=8000
WEB_PORT=5173
```

### 2.2 Backend (Python)

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r apps/api/requirements.txt
```

### 2.3 Frontend/Workspace (pnpm)

```bash
corepack enable
pnpm install
```

### 2.4 Dev calistirma (tek komut)

```bash
pnpm dev
```

Bu komut iki servisi ayni anda acacak:

- API: `http://localhost:8000`
- Web: `http://localhost:5173`

## 3) Monorepo Yapisi

```text
.
├─ apps/
│  ├─ api/
│  │  ├─ data/history.json
│  │  ├─ src/api/
│  │  │  ├─ app.py
│  │  │  ├─ config.py
│  │  │  ├─ history_store.py
│  │  │  ├─ job_manager.py
│  │  │  ├─ routes.py
│  │  │  ├─ runner_registry.py
│  │  │  └─ runners/
│  │  │     ├─ base.py
│  │  │     ├─ mock_runner.py
│  │  │     ├─ modelscope_t2v.py
│  │  │     └─ svd_img2vid.py
│  │  ├─ tests/
│  │  ├─ requirements.txt
│  │  └─ run.py
│  └─ web/
│     ├─ src/App.jsx
│     ├─ src/App.css
│     ├─ src/api.js
│     └─ vite.config.js
├─ models/
├─ outputs/
├─ packages/shared/
├─ .env.example
├─ package.json
└─ pnpm-workspace.yaml
```

## 4) API Dokumantasyonu

Base path: `/api`

### `GET /api/health`

```json
{
  "ok": true,
  "time": "2026-02-08T15:30:00+00:00",
  "modelsDirExists": true,
  "outputsDirExists": true
}
```

### `GET /api/models`

Taninan runnerlari doner (`mock-basic`, `svd-img2vid`, `modelscope-t2v`), model dosyalari kontrol edilir.

```json
[
  {
    "modelKey": "svd-img2vid",
    "displayName": "Stable Video Diffusion (Image-to-Video)",
    "modeSupported": ["image-to-video"],
    "isReady": false,
    "missingFiles": ["/ABS/PATH/models/svd/model_index.json"]
  }
]
```

### `POST /api/generate`

`multipart/form-data`

- `prompt` (string)
- `modelKey` (string)
- `mode` (`text-to-video` | `image-to-video`)
- `image` (opsiyonel dosya, image-to-video icin gerekli)
- `negativePrompt` (opsiyonel)
- `seed`, `fps`, `durationSec`, `width`, `height` (opsiyonel)

Cevap:

```json
{ "id": "<jobId>" }
```

### `GET /api/jobs?limit=20&offset=0`

History listeleme.

### `GET /api/jobs/:id`

Tek job detayi.

### `GET /api/jobs/:id/download`

`result.mp4` stream/download.

### `DELETE /api/jobs/:id`

History kaydini ve ilgili `outputs/<id>/` klasorunu siler.

### `POST /api/jobs/:id/rerun`

Ayni parametrelerle yeni is olusturur (opsiyonel iyilestirme endpointi).

## 5) history.json Semasi

`apps/api/data/history.json` bir dizi job kaydi tutar.

Kullanilan alanlar:

- `id`
- `createdAt`
- `updatedAt`
- `status`: `queued | running | succeeded | failed`
- `mode`: `text-to-video | image-to-video`
- `modelKey`
- `prompt`
- `negativePrompt`
- `seed`
- `durationSec`, `fps`, `width`, `height`
- `outputDir`, `outputVideoPath`
- `error`
- `meta`

Yaris durumlari icin `filelock` ile lock kullanilir.

## 6) Model Indirme Rehberi

Bu projede en az iki gercek runner desteklenir:

- `svd-img2vid` (Stable Video Diffusion)
- `modelscope-t2v` (ModelScope DAMO Text-to-Video)

Ek olarak model dosyasi gerektirmeyen test runner:

- `mock-basic`

### 6.1 Stable Video Diffusion (SVD) - image-to-video

- Model key: `svd-img2vid`
- Kaynak: [stabilityai/stable-video-diffusion-img2vid](https://huggingface.co/stabilityai/stable-video-diffusion-img2vid)
- Hedef klasor:
  - `/Users/vugarsafarzada/Developer/MyProjects/ai-video-generator/models/svd`
  - (genel kural: `<repo>/models/svd`)
- Beklenen minimum yapi:
  - `model_index.json`
  - diffusers alt klasorleri (`unet/`, `vae/`, `scheduler/`, vb.)
- Not: Model card ve lisans kosullarini mutlaka okuyun ve kabul edin.

### 6.2 ModelScope DAMO Text-to-Video - text-to-video

- Model key: `modelscope-t2v`
- Kaynak: [ali-vilab/modelscope-damo-text-to-video-synthesis](https://huggingface.co/ali-vilab/modelscope-damo-text-to-video-synthesis)
- Hedef klasor:
  - `/Users/vugarsafarzada/Developer/MyProjects/ai-video-generator/models/modelscope-t2v`
  - (genel kural: `<repo>/models/modelscope-t2v`)
- Beklenen minimum yapi:
  - `model_index.json`
  - diffusers alt klasorleri (`unet/`, `vae/`, `scheduler/`, `text_encoder/`, tokenizer dosyalari)

### 6.3 Model dosyasi olmadan calisma

Model indirmeden de uygulama acilir.

- `mock-basic` secilerek ucdan uca test yapabilirsiniz.
- Gercek model secili ama dosya eksikse API ve UI anlasilir hata verir, eksik dosya yollarini listeler.

## 7) Frontend Ozellikleri

- Model secimi ve readiness gorunumu
- Prompt + negative prompt
- text-to-video / image-to-video mode secimi
- image upload
- advanced ayarlar (seed/fps/duration/width/height)
- status polling (`GET /api/jobs/:id`)
- video preview + download
- history listesi + delete + rerun

## 8) Test, Lint, Format

Backend:

```bash
source .venv/bin/activate
pytest apps/api/tests
ruff check apps/api/src apps/api/tests
ruff format apps/api/src apps/api/tests
```

Frontend:

```bash
pnpm --filter web lint
pnpm --filter web build
```

## 9) Troubleshooting

### CUDA yok / GPU gorunmuyor

- `torch.cuda.is_available()` false ise CPU moduna duser.
- CPU modu calisir ama cok yavas olabilir.

### ffmpeg yok

- Sistem `ffmpeg` kurun (onerilir) veya `imageio-ffmpeg` paketinin yuklu oldugunu dogrulayin.

### Model bulunamadi

- `GET /api/models` ile `missingFiles` alanini kontrol edin.
- Model klasorunun tam path'i ve dosya isimlerini dogrulayin.

### ModelScope import hatasi (addict vb.)

- `modelscope-t2v` `.pth` formatinda ise native `modelscope` pipeline kullanilir.
- Eksik bagimlilik icin:
  - `source .venv/bin/activate`
  - `pip install -r apps/api/requirements.txt`
- Ozellikle `addict`, `datasets`, `oss2`, `simplejson`, `sortedcontainers`, `einops`, `opencv-python-headless`, `torchvision`, `open-clip-torch`, `ftfy` veya `pytorch-lightning` paketi eksikse benzer hata gorursunuz.
- `open-clip-torch` icin `3.x` yerine `2.x` kullanin (`open-clip-torch<3.0.0`).

### Out of VRAM

- `width/height`, `durationSec`, `fps` degerlerini dusurun.
- Baska processlerde GPU kullanimini kapatin.
- Gerekirse CPU moduna gecin.

### history.json bozuldu

- `apps/api/data/history.json` dosyasini yedekleyin, gecerli JSON oldugunu kontrol edin.
- Lock dosyasini silmeden once calisan API sureci olmadigindan emin olun.

## 10) Ilk Calistirma Dogrulama Checklist

1. `.env` olusturuldu.
2. Python venv aktif ve `apps/api/requirements.txt` yüklendi.
3. `pnpm install` tamamlandi.
4. `pnpm dev` ile web + api acildi.
5. `http://localhost:8000/api/health` -> `ok: true`
6. Web UI acildi, model listesi geldi.
7. `mock-basic` ile job olusturuldu, `outputs/<jobId>/result.mp4` olustu.
8. Gercek model klasoru eklendikten sonra `isReady=true` goruldu.

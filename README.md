# Social Media Archiver with Local AI Transcription

![CI](https://github.com/japazac3/05-social-media-archiver/actions/workflows/ci.yml/badge.svg)
![Python](https://img.shields.io/badge/python-3.10%2B-blue)

Archives complete TikTok, Instagram or YouTube accounts. It saves videos in original quality, photos and carousels, captions and dates. Every video gets an **AI transcript, SRT subtitles and timed segments**, and the result is a client-ready **Excel index**. Jobs are **resumable**: thousands of posts can be processed across interruptions without duplicates or lost work.

## Pipeline
```
config.yaml ─► yt-dlp (videos) ─┐
           └─► gallery-dl (photos, carousels) ─┤──► ingest metadata ─► SQLite state ─► faster-whisper ─► Excel / CSV index
                                                   (both tools' formats)   (per-post status)    (.txt .srt .json)
```

## Output
```
archive/
├── TikTok/demo/20261103_7300000000000000001/
│   ├── 7300000000000000001.mp4             original quality, no re-encode
│   ├── 7300000000000000001.info.json       full metadata
│   ├── 7300000000000000001.txt             transcript
│   ├── 7300000000000000001.srt             subtitles with timestamps
│   └── 7300000000000000001.segments.json   timed segments + detected language
├── Instagram/demo/20261105_ABC123/         carousel: every image of the post
├── state.db                                job state (resume / audit)
├── archive_index.xlsx                      Posts · Accounts · Failures
└── archive_index.csv
```
**Excel index**
- **Posts:** platform, account, publish date, a clickable post URL, caption, type (video/image/carousel), a clickable local file, duration, views, likes, language, status and transcript
- **Accounts:** posts, videos, transcribed, hours of video, first and last post, total views
- **Failures:** every post that couldn't be processed, with the reason

## Engineering details
- **Resumable at every stage.** Download archives skip finished posts. The SQLite state tracks `downloaded → transcribed / failed`, and re-ingesting never wipes transcription progress.
- **Fault-tolerant.** Corrupt media or posts without audio are logged as failures and retried up to N times. They never stop the batch.
- **Carousel aware.** Several image files are grouped back into one post.
- **Two download engines, one data model.** yt-dlp handles videos and gallery-dl handles Instagram images. Their metadata is normalized into the same schema.
- **Local transcription.** faster-whisper (int8 on CPU, float16 on GPU) means no per-minute API costs and no client data leaving the machine. It auto-detects the language and filters silence (VAD).
- **Polite pacing.** Randomized delays and retries reduce rate-limit blocks. Filters: `date_after` and `max_posts`.

## Run it
```bash
pip install -e ".[images,dev]"          # also needs ffmpeg on PATH
# edit config.yaml with the accounts to archive
social-archiver run
social-archiver run --skip-download     # re-transcribe or re-index only
social-archiver status                  # {'transcribed': 412, 'downloaded': 37, 'failed': 3}
pytest -v
```
Docker (ffmpeg included):
```bash
docker build -t social-archiver .
docker run --rm -v "$PWD/config.yaml:/app/config.yaml" -v "$PWD/archive:/app/archive" social-archiver run
```

## Tests (offline)
They build a fake archive the way yt-dlp and gallery-dl would leave it: a real video, a corrupt video and a carousel. Whisper is replaced by a stub. The tests check:
- Metadata ingestion for both formats, carousel grouping and date handling
- Transcription writes TXT, SRT and segments; failures are recorded and retried; progress survives re-ingestion
- The Excel index structure and hyperlinks, and the CLI end-to-end

## Responsible use
Archive only content you own or are authorized to archive (brand accounts, clients' own channels, legal or compliance holds), and respect each platform's terms. Instagram requires a logged-in session through browser cookies.

## Tech
Python · yt-dlp · gallery-dl · faster-whisper · ffmpeg · SQLite · pandas · openpyxl · pytest · Docker

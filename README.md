# TuoiTre.vn Category Crawler

## Overview

This project is a Python-based web crawler designed to scrape news articles from **TuoiTre.vn** by category.  
It extracts structured content from each post, including metadata, multimedia, reactions, and comments, while ensuring compliance with all assignment requirements.

The crawler supports:
- Multiple categories
- RSS-based article discovery
- Static and dynamic audio extraction
- Comment and reaction scraping
- Robust error handling
- Assignment constraint enforcement

---

## Features

- ✅ Scrape **at least 3 categories**
- ✅ Collect **a minimum of 100 posts** in total
- ✅ Ensure **at least one post has ≥20 comments**
- ✅ Extract the following data:
  - Post ID
  - Title
  - Content (HTML and plain text)
  - Author
  - Publish date
  - Category
  - Images (downloaded locally)
  - Audio podcast (static and dynamic)
  - Reactions
  - Nested comments
- ✅ Graceful handling of:
  - Missing data
  - Network failures
  - Invalid URLs
  - JavaScript-loaded content

---

## Project Structure

```

.
├── main.py        # Entry point and assignment validation
├── crawler.py     # Core crawling, extraction, and download logic
├── models.py      # Data models (PostRecord, CommentNode, MediaFile)
├── data/          # Saved JSON post data
├── images/        # Downloaded images (grouped by postId)
├── audio/         # Downloaded audio files
└── README.md

````

---

## Requirements

- Python **3.9+**
- Required Python packages:
  ```bash
  pip install requests beautifulsoup4 playwright
  playwright install
````

---

## Usage

```bash
python main.py \
    "https://tuoitre.vn/the-gioi.htm" \
    "https://tuoitre.vn/phap-luat.htm" \
    "https://tuoitre.vn/thoi-su.htm" \
    -n 50 \
    --log INFO
```

---

## Output

### Articles

Each article is saved as a JSON file:

```
data/<postId>.json
```

### Images

Images extracted from each post are saved as:

```
images/<postId>/<image_name>
```

### Audio (if available)

Audio podcasts associated with posts are saved as:

```
audio/<postId>.mp3
```

---

## Notes

* RSS feeds are used to ensure stable and reliable article discovery.
* Audio content is detected using both static HTML parsing and dynamic JavaScript rendering via **Playwright**.
* Comments are fetched using TuoiTre.vn’s official comment API.
* The program exits with a clear error message if mandatory assignment constraints are not met.

---

## Status
✅ Assignment-compliant
✅ Robust against missing and dynamic data
✅ Ready for evaluation and submission
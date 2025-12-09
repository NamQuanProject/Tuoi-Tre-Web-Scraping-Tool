# main.py
import argparse
import logging
import sys
from pathlib import Path
from urllib.parse import urlparse

import requests
from bs4 import BeautifulSoup

from crawler import HttpClient, fetch_article


# ---------------------------- Utils ----------------------------

def get_rss_url(category_url: str) -> str:
    """Convert TuoiTre category URL to RSS URL"""
    parsed = urlparse(category_url)
    slug = Path(parsed.path).stem
    return f"{parsed.scheme}://{parsed.netloc}/rss/{slug}.rss"


def fatal(msg: str):
    logging.error(msg)
    sys.exit(1)


# ---------------------------- Main ----------------------------

def main():
    parser = argparse.ArgumentParser(
        description="TuoiTre.vn Category Crawler (Assignment-Compliant)"
    )
    parser.add_argument(
        "categories",
        nargs="+",
        help="Category URLs (minimum 3)",
    )
    parser.add_argument(
        "-n",
        "--num-per-category",
        type=int,
        required=True,
        help="Number of posts per category"
    )
    parser.add_argument(
        "--log",
        default="INFO",
        help="Logging level (DEBUG, INFO, WARNING, ERROR)"
    )
    args = parser.parse_args()

    # -------------------- Validation --------------------

    if len(args.categories) < 3:
        fatal("At least 3 category URLs are required.")

    if args.num_per_category * len(args.categories) < 100:
        fatal("Total number of posts must be at least 100.")

    # -------------------- Logging --------------------

    logging.basicConfig(
        level=getattr(logging, args.log.upper(), logging.INFO),
        format="%(asctime)s [%(levelname)s] %(message)s"
    )

    client = HttpClient()
    total_posts = 0
    has_big_comment_post = False   # ✅ GLOBAL

    # -------------------- Crawling --------------------

    for category_url in args.categories:
        logging.info("Processing category: %s", category_url)

        rss_url = get_rss_url(category_url)

        try:
            resp = requests.get(rss_url, timeout=15)
            resp.raise_for_status()
        except Exception as e:
            fatal(f"Failed to fetch RSS feed {rss_url}: {e}")

        soup = BeautifulSoup(resp.content, "xml")
        links = [item.link.text.strip() for item in soup.find_all("item")]

        if not links:
            fatal(f"No posts found in RSS feed: {rss_url}")

        fetched = 0

        for link in links:
            if fetched >= args.num_per_category:
                break

            try:
                post = fetch_article(client, link)
            except Exception as e:
                logging.warning("Error fetching article %s: %s", link, e)
                continue

            if not post:
                continue

            # Validate essential content
            if not getattr(post, "title", None) or not getattr(post, "content", None):
                logging.warning("Skipping incomplete article: %s", link)
                continue

            fetched += 1
            total_posts += 1

            # ✅ GLOBAL ≥20 comments check
            if (
                not has_big_comment_post
                and post.comments
                and len(post.comments) >= 20
            ):
                has_big_comment_post = True
                logging.info(
                    "Found ≥20 comment post: %s (%d comments)",
                    post.postId,
                    len(post.comments)
                )

        if fetched < args.num_per_category:
            fatal(
                f"Category {category_url} produced only "
                f"{fetched}/{args.num_per_category} posts."
            )

        logging.info(
            "Completed category %s: %d posts collected",
            category_url,
            fetched
        )

    # -------------------- Final mandatory checks --------------------

    if total_posts < 100:
        fatal(f"Total collected posts {total_posts} < 100")

    if not has_big_comment_post:
        fatal("Requirement violated: No post with ≥20 comments found globally")

    logging.info(
        "SUCCESS ✅ %d posts collected across %d categories (≥20 comment post found)",
        total_posts,
        len(args.categories)
    )


if __name__ == "__main__":
    main()

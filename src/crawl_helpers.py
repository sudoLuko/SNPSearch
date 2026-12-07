import requests
from urllib.parse import urlsplit
from urllib.robotparser import RobotFileParser
import re

"""
    Helpers that are shared between the two crawlers, some adapted from Assignment 1.
"""

# fetch and parse the robots.txt, return the parser and the crawl delay
def load_robots(url, user_agent):
    parser = RobotFileParser()
    split_url = urlsplit(url)

    robot_url = split_url.scheme + "://" + split_url.hostname + "/robots.txt"

    parser.set_url(robot_url)

    try:
        robots_response = requests.get(
            url=robot_url,
            headers={"User-Agent": user_agent},
            timeout=10
        )
        robots_response.raise_for_status()
        parser.parse(robots_response.text.splitlines())
    except Exception as e:
        print(e)
        raise

    crawl_delay = parser.crawl_delay(user_agent)
    # wait one second between requests if robots.txt gives us no delay
    if crawl_delay == None:
        return parser, 1

    return parser, crawl_delay

def get_base_url(url):
    return f"{urlsplit(url).scheme}://{urlsplit(url).hostname}"

# decide whether a page is on topic or not based on topic_words and skip_words
def is_on_topic(categories, topic_words, skip_words):
    # first check if any of the passed catgories match items in the skip list
    for category in categories:
        for word in skip_words:
            if re.search(word, category, re.IGNORECASE):
                return False

    # then check if the category is on topic by looking for topic words
    for category in categories:
        for word in topic_words:
            if re.search(word, category, re.IGNORECASE):
                return True
            
    return False
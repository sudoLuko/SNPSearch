import requests
from urllib.parse import urlsplit
from urllib.robotparser import RobotFileParser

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
    if crawl_delay == None:
        return parser, 1

    return parser, crawl_delay

def get_base_url(url):
    return f"{urlsplit(url).scheme}://{urlsplit(url).hostname}"


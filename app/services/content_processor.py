from bs4 import BeautifulSoup


class ContentProcessor:

    @staticmethod
    def process(html: str) -> dict:
        """Extract meaningful business information from HTML."""

        soup = BeautifulSoup(html, "html.parser")

        title = (
            soup.title.get_text(strip=True)
            if soup.title
            else ""
        )

        description_tag = soup.find(
            "meta",
            attrs={"name": "description"}
        )

        description = (
            description_tag.get("content", "").strip()
            if description_tag
            else ""
        )

        headings = {
            "h1": [
                tag.get_text(" ", strip=True)
                for tag in soup.find_all("h1")
            ],
            "h2": [
                tag.get_text(" ", strip=True)
                for tag in soup.find_all("h2")
            ],
            "h3": [
                tag.get_text(" ", strip=True)
                for tag in soup.find_all("h3")
            ],
        }

        for tag in soup([
            "script",
            "style",
            "noscript",
            "svg",
            "iframe",
            "form"
        ]):
            tag.decompose()

        main_content = soup.find("main") or soup.body or soup

        text = main_content.get_text(
            separator=" ",
            strip=True
        )

        return {
            "title": title,
            "meta_description": description,
            "headings": headings,
            "content": text[:20000],
            "word_count": len(text.split()),
        }
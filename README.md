# rozetka-mcp

An MCP server that wraps the [Rozetka.com.ua](https://rozetka.com.ua/) public read-only API so you can search products, browse categories, read reviews, and look up sellers from inside an MCP-aware client (Claude Code, Claude Desktop, etc.).

Read-only — no cart, no orders, no auth required.

## Tools

23 tools across six groups:

**Search & catalog**
- `search_products(text, page, sort, section_id, producer, seller, price_min, price_max, state)` — full-text search.
- `browse_category(category_id, page, sort, seller, state, price_min, price_max, producer, custom_filters)` — browse a category with filters.
- `browse_url(url)` — load a Rozetka catalog URL directly.
- `get_category(category_id)` — category metadata + breadcrumbs.
- `get_category_tree()` — full mega-menu (large; cache it).
- `get_super_portals()` — landing-page category IDs.

**Products**
- `get_product(product_id, is_group)` — richest single-product payload.
- `get_products(product_ids)` — batch details, up to 60 IDs.
- `get_product_prices(product_ids)` — cheap multi-product price refresh.
- `get_product_description(product_id)` — long-form description + rich-content blocks.
- `get_product_characteristics(product_id)` — grouped tech specs.
- `get_product_seo_tags(product_id)` — related/cross-link tags.
- `get_product_marketing(product_id)` — tags + promotions + super-offer + gifts (combined).
- `get_product_guarantee(product_id, category_id)` — warranty info.
- `get_product_accessories(product_id)` — recommended accessories.

**Reviews**
- `list_reviews(product_id, page, sort, limit, type, top_seller_id)` — reviews or Q&A (`type='comment'|'question'`).
- `get_review_summary(product_ids)` — aggregate rating + per-star counts.
- `list_review_attachments(product_id, attachment_type, limit, offset)` — photos/videos posted by reviewers.

**Sellers**
- `get_seller(seller_owox_id)` — seller info (Rozetka itself is `5`).
- `get_seller_by_name(name)` — look up by URL slug.
- `get_seller_rating(seller_owox_id)` — full rating breakdown.

**Locations**
- `get_user_location()` — IP-based city detection.
- `get_city(city_id)` — city details by UUID.

## Install

Requires Python 3.10+. With [uv](https://docs.astral.sh/uv/):

```sh
git clone https://github.com/jlight/rozetka-mcp.git
cd rozetka-mcp
uv sync
```

## Run

```sh
uv run rozetka-mcp
```

The server speaks MCP over stdio. By default it asks Rozetka for Ukrainian (`lang=ua`, `country=UA`); override with environment variables:

```sh
ROZETKA_LANG=ru ROZETKA_COUNTRY=UA uv run rozetka-mcp
```

## Wire it into Claude Code

```sh
claude mcp add rozetka -- uv --directory /absolute/path/to/rozetka-mcp run rozetka-mcp
```

Or add it manually to your Claude Code MCP config:

```json
{
  "mcpServers": {
    "rozetka": {
      "command": "uv",
      "args": ["--directory", "/absolute/path/to/rozetka-mcp", "run", "rozetka-mcp"]
    }
  }
}
```

## How it works

Most Rozetka API hosts (`common-api`, `xl-catalog-api`, `product-api`) sit behind Cloudflare and reject plain `requests` / `httpx` traffic. This server uses [`curl_cffi`](https://github.com/yifeikong/curl_cffi) with Chrome TLS impersonation to look like a real browser, which is the same approach used by community wrappers like [`ALERTua/rozetka_api`](https://github.com/ALERTua/rozetka_api).

The Rozetka API is unofficial — endpoints can change. Treat it as best-effort.

## License

MIT. See [LICENSE](LICENSE).

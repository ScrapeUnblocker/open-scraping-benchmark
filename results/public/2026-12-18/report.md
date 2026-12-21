# Open Scraping Benchmark run

Seed `2026-12-18`, 50 sites, started 2026-12-18T13:35:19+00:00.

Pages gone from their site (two providers were told 404 or 410 or shown another of the site's pages in their place, or one was and no provider got the real page), left out of every total: 14.

## Totals

| Provider | Calls | OK | Success | Median OK | p90 OK | Blocked | Wrong page | Provider error |
|---|---|---|---|---|---|---|---|---|
| scrapeunblocker | 480 | 442 | 92.1% | 3.6 s | 16.1 s | 18 | 0 | 20 |
| zyte | 480 | 384 | 80.0% | 21.5 s | 59.7 s | 2 | 2 | 92 |
| brightdata | 480 | 349 | 72.7% | 7.5 s | 60.5 s | 62 | 0 | 69 |
| nimble | 480 | 345 | 71.9% | 25.2 s | 65.1 s | 21 | 20 | 94 |

## By site (OK / calls)

| Site | scrapeunblocker | zyte | brightdata | nimble |
|---|---|---|---|---|
| amazon.com | 10/10 | 9/10 | 9/10 | 8/10 |
| walmart.com | 10/10 | 2/10 | 6/10 | 9/10 |
| target.com | 10/10 | 10/10 | 7/10 | 10/10 |
| bestbuy.com | 7/10 | 4/10 | 8/10 | 3/10 |
| homedepot.com | 4/10 | 2/10 | 8/10 | 5/10 |
| lowes.com | 9/10 | 2/10 | 7/10 | 6/10 |
| costco.com | 10/10 | 4/10 | 6/10 | 9/10 |
| wayfair.com | 10/10 | 7/10 | 7/10 | 10/10 |
| newegg.com | 10/10 | 10/10 | 8/10 | 9/10 |
| zalando.de | 10/10 | 10/10 | 10/10 | 10/10 |
| otto.de | 9/10 | 4/10 | 2/10 | 8/10 |
| allegro.pl | 9/10 | 9/10 | 8/10 | 10/10 |
| argos.co.uk | 10/10 | 3/10 | 9/10 | 6/10 |
| currys.co.uk | 10/10 | 10/10 | 9/10 | 5/10 |
| mediamarkt.de | 10/10 | 10/10 | 10/10 | 10/10 |
| bol.com | 0/10 | 10/10 | 9/10 | 1/10 |
| cdiscount.com | 10/10 | 10/10 | 9/10 | 9/10 |
| idealo.de | 10/10 | 10/10 | 10/10 | 10/10 |
| mercadolibre.com.mx | 0/6 | 6/6 | 3/6 | 0/6 |
| magazineluiza.com.br | 10/10 | 9/10 | 0/10 | 0/10 |
| flipkart.com | 10/10 | 10/10 | 10/10 | 10/10 |
| rakuten.co.jp | 10/10 | 10/10 | 9/10 | 10/10 |
| aliexpress.com | 10/10 | 10/10 | 7/10 | 10/10 |
| ebay.com | 9/10 | 10/10 | 7/10 | 1/10 |
| etsy.com | 10/10 | 10/10 | 9/10 | 8/10 |
| nike.com | 10/10 | 10/10 | 10/10 | 10/10 |
| sephora.com | 10/10 | 9/10 | 10/10 | 9/10 |
| autoscout24.de | 9/9 | 9/9 | 0/9 | 8/9 |
| mobile.de | 10/10 | 0/10 | 0/10 | 6/10 |
| cars.com | 9/10 | 9/10 | 7/10 | 9/10 |
| autotrader.co.uk | 8/8 | 8/8 | 0/8 | 8/8 |
| otomoto.pl | 10/10 | 10/10 | 10/10 | 9/10 |
| carmax.com | 9/10 | 8/10 | 6/10 | 7/10 |
| zillow.com | 10/10 | 0/10 | 10/10 | 10/10 |
| realtor.com | 10/10 | 10/10 | 0/10 | 5/10 |
| redfin.com | 8/10 | 9/10 | 9/10 | 3/10 |
| rightmove.co.uk | 10/10 | 10/10 | 10/10 | 10/10 |
| idealista.com | 6/6 | 6/6 | 6/6 | 5/6 |
| immobilienscout24.de | 6/9 | 9/9 | 9/9 | 0/9 |
| funda.nl | 10/10 | 3/10 | 6/10 | 9/10 |
| booking.com | 10/10 | 9/10 | 9/10 | 4/10 |
| tripadvisor.com | 10/10 | 10/10 | 8/10 | 1/10 |
| airbnb.com | 10/10 | 10/10 | 8/10 | 10/10 |
| indeed.com | 6/7 | 0/7 | 0/7 | 0/7 |
| stepstone.de | 9/9 | 9/9 | 9/9 | 9/9 |
| kleinanzeigen.de | 10/10 | 10/10 | 10/10 | 10/10 |
| leboncoin.fr | 7/7 | 6/7 | 7/7 | 7/7 |
| marktplaats.nl | 9/9 | 9/9 | 9/9 | 9/9 |
| trustpilot.com | 9/10 | 10/10 | 0/10 | 10/10 |
| yelp.com | 10/10 | 10/10 | 9/10 | 0/10 |

## Settings

- **brightdata**: Web Unlocker API, POST /request, format=raw, zone from BRIGHT_DATA_ZONE
- **nimble**: Extract API v2, POST /v2/extract, driver=vx10-pro, render=true, formats=[html]
- **zyte**: POST /v1/extract, browserHtml=true
- **scrapeunblocker**: POST /getPageSource, default settings

# Open Scraping Benchmark run

Seed `2026-12-28`, 50 sites, started 2026-12-28T04:12:38+00:00.

Pages gone from their site (two providers were told 404 or 410 or shown another of the site's pages in their place, or one was and no provider got the real page), left out of every total: 7.

## Totals

| Provider | Calls | OK | Success | Change since 2026-12-18 | Median OK | p90 OK | Blocked | Wrong page | Provider error |
|---|---|---|---|---|---|---|---|---|---|
| scrapeunblocker | 483 | 465 | 96.3% | +4.2 p.p. | 2.6 s | 16.9 s | 1 | 0 | 17 |
| brightdata | 483 | 386 | 79.9% | +7.2 p.p. | 5.2 s | 41.2 s | 51 | 1 | 45 |
| zyte | 483 | 380 | 78.7% | -1.3 p.p. | 19.3 s | 42.8 s | 1 | 1 | 101 |
| nimble | 483 | 359 | 74.3% | +2.5 p.p. | 10.4 s | 36.9 s | 21 | 23 | 80 |

## By site (OK / calls)

| Site | scrapeunblocker | brightdata | zyte | nimble |
|---|---|---|---|---|
| amazon.com | 10/10 | 7/10 | 10/10 | 2/10 |
| walmart.com | 10/10 | 10/10 | 8/10 | 10/10 |
| target.com | 10/10 | 9/10 | 10/10 | 10/10 |
| bestbuy.com | 10/10 | 6/10 | 10/10 | 3/10 |
| homedepot.com | 10/10 | 10/10 | 1/10 | 8/10 |
| lowes.com | 4/10 | 10/10 | 0/10 | 10/10 |
| costco.com | 10/10 | 9/10 | 7/10 | 10/10 |
| wayfair.com | 10/10 | 7/10 | 2/10 | 10/10 |
| newegg.com | 10/10 | 10/10 | 10/10 | 10/10 |
| zalando.de | 10/10 | 10/10 | 10/10 | 10/10 |
| otto.de | 10/10 | 8/10 | 3/10 | 9/10 |
| allegro.pl | 10/10 | 8/10 | 0/10 | 0/10 |
| argos.co.uk | 10/10 | 7/10 | 10/10 | 8/10 |
| currys.co.uk | 10/10 | 10/10 | 10/10 | 3/10 |
| mediamarkt.de | 10/10 | 10/10 | 10/10 | 10/10 |
| bol.com | 10/10 | 10/10 | 10/10 | 1/10 |
| cdiscount.com | 10/10 | 10/10 | 10/10 | 10/10 |
| idealo.de | 10/10 | 10/10 | 10/10 | 10/10 |
| mercadolibre.com.mx | 0/8 | 5/8 | 7/8 | 0/8 |
| magazineluiza.com.br | 10/10 | 10/10 | 10/10 | 0/10 |
| flipkart.com | 10/10 | 10/10 | 10/10 | 10/10 |
| rakuten.co.jp | 10/10 | 10/10 | 10/10 | 10/10 |
| aliexpress.com | 10/10 | 6/10 | 10/10 | 10/10 |
| ebay.com | 10/10 | 8/10 | 9/10 | 0/10 |
| etsy.com | 10/10 | 10/10 | 10/10 | 10/10 |
| nike.com | 10/10 | 10/10 | 10/10 | 10/10 |
| sephora.com | 10/10 | 8/10 | 8/10 | 9/10 |
| autoscout24.de | 10/10 | 0/10 | 10/10 | 10/10 |
| mobile.de | 10/10 | 0/10 | 0/10 | 6/10 |
| cars.com | 10/10 | 10/10 | 10/10 | 10/10 |
| autotrader.co.uk | 10/10 | 0/10 | 10/10 | 10/10 |
| otomoto.pl | 10/10 | 10/10 | 10/10 | 10/10 |
| carmax.com | 10/10 | 7/10 | 10/10 | 10/10 |
| zillow.com | 10/10 | 10/10 | 0/10 | 10/10 |
| realtor.com | 9/10 | 0/10 | 0/10 | 9/10 |
| redfin.com | 9/10 | 10/10 | 10/10 | 3/10 |
| rightmove.co.uk | 10/10 | 10/10 | 10/10 | 10/10 |
| idealista.com | 6/6 | 4/6 | 4/6 | 2/6 |
| immobilienscout24.de | 9/9 | 9/9 | 9/9 | 0/9 |
| funda.nl | 10/10 | 9/10 | 1/10 | 7/10 |
| booking.com | 10/10 | 10/10 | 10/10 | 10/10 |
| tripadvisor.com | 10/10 | 9/10 | 10/10 | 0/10 |
| airbnb.com | 9/10 | 10/10 | 10/10 | 10/10 |
| indeed.com | 9/10 | 0/10 | 1/10 | 1/10 |
| stepstone.de | 10/10 | 10/10 | 10/10 | 10/10 |
| kleinanzeigen.de | 10/10 | 10/10 | 10/10 | 10/10 |
| leboncoin.fr | 8/8 | 8/8 | 8/8 | 8/8 |
| marktplaats.nl | 10/10 | 10/10 | 10/10 | 10/10 |
| trustpilot.com | 10/10 | 0/10 | 10/10 | 10/10 |
| yelp.com | 2/2 | 2/2 | 2/2 | 0/2 |

## Sites that changed since 2026-12-18

| Site | Provider | 2026-12-18 | This run |
|---|---|---|---|
| allegro.pl | nimble | 10/10 | 0/10 |
| allegro.pl | zyte | 9/10 | 0/10 |
| amazon.com | nimble | 8/10 | 2/10 |
| argos.co.uk | zyte | 3/10 | 10/10 |
| bestbuy.com | scrapeunblocker | 7/10 | 10/10 |
| bestbuy.com | zyte | 4/10 | 10/10 |
| bol.com | scrapeunblocker | 0/10 | 10/10 |
| booking.com | nimble | 4/10 | 10/10 |
| carmax.com | nimble | 7/10 | 10/10 |
| cars.com | brightdata | 7/10 | 10/10 |
| costco.com | brightdata | 6/10 | 9/10 |
| funda.nl | brightdata | 6/10 | 9/10 |
| homedepot.com | nimble | 5/10 | 8/10 |
| homedepot.com | scrapeunblocker | 4/10 | 10/10 |
| idealista.com | brightdata | 6/6 | 4/6 |
| idealista.com | nimble | 5/6 | 2/6 |
| idealista.com | zyte | 6/6 | 4/6 |
| immobilienscout24.de | scrapeunblocker | 6/9 | 9/9 |
| lowes.com | brightdata | 7/10 | 10/10 |
| lowes.com | nimble | 6/10 | 10/10 |
| lowes.com | scrapeunblocker | 9/10 | 4/10 |
| magazineluiza.com.br | brightdata | 0/10 | 10/10 |
| otto.de | brightdata | 2/10 | 8/10 |
| realtor.com | nimble | 5/10 | 9/10 |
| realtor.com | zyte | 10/10 | 0/10 |
| walmart.com | brightdata | 6/10 | 10/10 |
| walmart.com | zyte | 2/10 | 8/10 |
| wayfair.com | zyte | 7/10 | 2/10 |

## Settings

- **brightdata**: Web Unlocker API, POST /request, format=raw, zone from BRIGHT_DATA_ZONE
- **nimble**: Extract API v2, POST /v2/extract, driver=vx10-pro, render=true, formats=[html]
- **scrapeunblocker**: POST /getPageSource, default settings
- **zyte**: POST /v1/extract, browserHtml=true

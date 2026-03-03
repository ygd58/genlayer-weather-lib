# genlayer-weather-lib

Secure, multi-source weather data for GenLayer Intelligent Contracts.

Fetches real-time weather via OpenWeatherMap, WeatherAPI, and Open-Meteo,
reaches validator consensus, and never exposes API keys on-chain.

## Quick links

- contracts/WeatherOracle.py       — main oracle contract
- contracts/WeatherAggregator.py   — weighted multi-source aggregator
- contracts/SecureApiKey.py        — off-chain secret key manager
- examples/basic_weather.py        — simple usage
- examples/defi_weather_trigger.py — parametric insurance demo
- examples/multi_source.py         — multi-city comparison
- docs/README.md                   — full documentation
- docs/SECURITY.md                 — API key security guide

## One-liner deploy (GenLayer Studio)

Upload any .py file from contracts/ via https://studio.genlayer.com

## License

MIT

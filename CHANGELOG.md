# Changelog

All notable changes to AURORA-NAV will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [1.1.1](https://github.com/alovladi007/AURORA-NAV/compare/v1.1.0...v1.1.1) (2027-01-01)

### 🐛 Bug Fixes

* **frontend:** New Year hydration crash on the landing page ([2711b00](https://github.com/alovladi007/AURORA-NAV/commit/2711b0076f336fe1c2186c00cd42778b39c304ab)), closes [#418](https://github.com/alovladi007/AURORA-NAV/issues/418)

## [1.1.0](https://github.com/alovladi007/AURORA-NAV/compare/v1.0.0...v1.1.0) (2026-12-31)

### 🚀 Features

* **buoys:** add 268 station-years of NOAA observations, wave models and tests ([fb6711a](https://github.com/alovladi007/AURORA-NAV/commit/fb6711a0d66ded03d74c92e2efa90a3e83b0c0fd))
* **deploy:** one-command Google Cloud Run deployment ([c6711fa](https://github.com/alovladi007/AURORA-NAV/commit/c6711fab4e94758fd7df2677b7472e029ba387b1))
* **hydrography:** ship 15 validated NOAA climate fields and align sound speed calculations ([ca73f60](https://github.com/alovladi007/AURORA-NAV/commit/ca73f60b49122d3c44c0f509c5a1ba6cc98aa025))
* **ocean-ai:** add source-grounded retrieval, a trained decoder and optional LoRA training ([9a9499f](https://github.com/alovladi007/AURORA-NAV/commit/9a9499f50fa476ab8eec952c76f5d87eaf8f1d4b))
* **ocean:** add regional ETOPO relief, transects and historical Atlantic storm search ([e7cf7e7](https://github.com/alovladi007/AURORA-NAV/commit/e7cf7e7967e361ff4078d9340e36dfb049b5252a))

### 🐛 Bug Fixes

* **backend:** SQLAlchemy 2.1 compat + lint debt down to zero ([9fa4f23](https://github.com/alovladi007/AURORA-NAV/commit/9fa4f2334dcfb81d0344c7b1e958573ce004558b))
* **frontend:** upgrade Next 14.1→15.5 + React 19 to clear critical CVEs ([d19f450](https://github.com/alovladi007/AURORA-NAV/commit/d19f4509b9c4cfba2df46eb4f5001bf7a4d2c610))

### 👷 CI/CD

* make every workflow that fires on main actually able to pass ([cdbe30d](https://github.com/alovladi007/AURORA-NAV/commit/cdbe30db25f7488a10507618e1e3b7dd3ecf3b15))

## 1.0.0 (2026-08-09)

### 🚀 Features

* add 4 advanced interactive demo pages ([edd774e](https://github.com/alovladi007/AURORA-NAV/commit/edd774e84ebf07330d4675bddfaa78ce5ec89c92))
* add 4 advanced navigation demo pages with interactive simulations ([7eaaac0](https://github.com/alovladi007/AURORA-NAV/commit/7eaaac064ebb7bc8196ad112a51d71b8ed1a7508))
* add 5 advanced communications demo pages completing all 11 comms demos ([f4008ce](https://github.com/alovladi007/AURORA-NAV/commit/f4008ce8708f6fa9c0cf2856ec040ca078075973))
* add advanced communication simulation modules ([f522070](https://github.com/alovladi007/AURORA-NAV/commit/f5220706d845bb22ded1c796ae0fb2dec457d0bd))
* add channel model and FEC demo pages ([6a7c204](https://github.com/alovladi007/AURORA-NAV/commit/6a7c2048a2f1abd9de6ef5e49e012fb27826d698))
* add cloud deployment guides with Terraform (AWS/GCP/Azure) ([7f916ec](https://github.com/alovladi007/AURORA-NAV/commit/7f916ec5570588243693955d2ca79220017fe60d))
* add complete production automation suite ([4eb28f3](https://github.com/alovladi007/AURORA-NAV/commit/4eb28f3aac4ed23fd5fa231cfe4b7686fb1953f6))
* add comprehensive backend test suite with pytest ([8eaf450](https://github.com/alovladi007/AURORA-NAV/commit/8eaf4504d71c1075c30f83585f74227ea671fad1))
* add comprehensive ML demo pages with interactive visualizations ([f2e1d59](https://github.com/alovladi007/AURORA-NAV/commit/f2e1d59970199e858780c704780ed0f697e8a27c))
* add comprehensive ML models for AUV navigation enhancement ([d7343b8](https://github.com/alovladi007/AURORA-NAV/commit/d7343b8208498635f748d59bde50154642ac290d))
* add contact section to landing page ([01dc8d2](https://github.com/alovladi007/AURORA-NAV/commit/01dc8d21a929642e281c316a0cac3d67b8910621))
* add enterprise scaling and production features (Phase 3) ([5a7958c](https://github.com/alovladi007/AURORA-NAV/commit/5a7958c0d5d9e21ed8c025890d75cbf55fa5220e))
* add frontend testing infrastructure with Jest and React Testing Library ([f35089d](https://github.com/alovladi007/AURORA-NAV/commit/f35089d7dfd9a8d10eb4830d1fbd92246ff7dcd6))
* add hardware abstraction layer for real-world AUV deployment ([eccaa49](https://github.com/alovladi007/AURORA-NAV/commit/eccaa49116e381b7b8843d78e8f9eb92a7c83e1b))
* add input validation for mission waypoints and config (P1) ([f27666f](https://github.com/alovladi007/AURORA-NAV/commit/f27666fb9a8487ad6db9a9ffc2e73f3ddc1c6550))
* add interactive demo pages and API endpoints ([f8916a1](https://github.com/alovladi007/AURORA-NAV/commit/f8916a1ee7a506fde31af257c98a564d8d58e7ec))
* add member management and audit log viewer UIs (P1) ([38ccca6](https://github.com/alovladi007/AURORA-NAV/commit/38ccca61622d3c6ac28c750cea6e0e446075cdff))
* Add Mission Configurator, system presets API, docs, and optimize FEC ([e979a7f](https://github.com/alovladi007/AURORA-NAV/commit/e979a7fd396cee7d2e0c117f3fa0cbb8796237d5))
* add modulate/demodulate/spectral-efficiency to modulation module ([8931bec](https://github.com/alovladi007/AURORA-NAV/commit/8931bec6af69d7901e04a09ddaf425eda6e08951))
* add navigation and communications overview pages ([ceaaf1d](https://github.com/alovladi007/AURORA-NAV/commit/ceaaf1dd8aa61b7639bfea165d89a8e4b55dd9a5))
* add organization dashboard and projects management UI ([966918d](https://github.com/alovladi007/AURORA-NAV/commit/966918d20630dbf9c3c62e9e6cb1f6d22dfbef6f))
* add organization dashboard endpoint (Phase 1-1/9) ([99a70ae](https://github.com/alovladi007/AURORA-NAV/commit/99a70ae35cbcec6450df5d809fdd35bd64c108c7))
* add production-ready operational features (Phase 1 & 2) ([6744867](https://github.com/alovladi007/AURORA-NAV/commit/67448676e04f3706e097b9c9881b3e92126ad0d9))
* add Project/Mission/Run CRUD UI with live monitoring (P0 - missing workflows) ([42f9c72](https://github.com/alovladi007/AURORA-NAV/commit/42f9c727adf0c667bdf467345f315f0f51664e6e))
* add Prometheus metrics endpoint (Phase 1-6/9) ([57caccc](https://github.com/alovladi007/AURORA-NAV/commit/57caccc28c0bbe662498d633c1b860eb7c4ff84c))
* add run results detail page with charts + results endpoint + DB indexes ([1e51463](https://github.com/alovladi007/AURORA-NAV/commit/1e5146372c5d0ee6ad2a652289b18a11a7feb96c))
* add supported hardware section to landing page ([4090588](https://github.com/alovladi007/AURORA-NAV/commit/40905887b58d735947225f5e63dd051d3a1a0393))
* close demo-vs-claims gaps — real EKF on demo page, GDOP heatmap, measured copy ([14660e9](https://github.com/alovladi007/AURORA-NAV/commit/14660e98cd2d259a214892679a8404466a5b4a8c))
* complete CI/CD pipeline with GitOps ([a5085a7](https://github.com/alovladi007/AURORA-NAV/commit/a5085a7662b308833eaed37549ba4b15e22e653e))
* complete enterprise integration layer - 100% CONNECTED! ([f8d4a5b](https://github.com/alovladi007/AURORA-NAV/commit/f8d4a5b26220d626ee7edee4c670a92959b75ef5))
* complete Kubernetes deployment with MLOps platform ([ec91cf3](https://github.com/alovladi007/AURORA-NAV/commit/ec91cf3aee6d6de03bd18a3d42931d437a47dd34))
* enable authentication system and update documentation ([c16926a](https://github.com/alovladi007/AURORA-NAV/commit/c16926a7ffeda6bc87e1527091f5071b17d2c926))
* enhance architecture documentation ([fbf9dcf](https://github.com/alovladi007/AURORA-NAV/commit/fbf9dcfa6ef8daf4defc44990d6a59787c0756f3))
* expand seed data with comprehensive sample data (Phase 1-5/9) ([e2c473d](https://github.com/alovladi007/AURORA-NAV/commit/e2c473dc006abfbe031047787722fc4a40750056))
* implement Apache Flink streaming (Session 7) ([4acdc91](https://github.com/alovladi007/AURORA-NAV/commit/4acdc913913a74085534c4bdb304907e993cb4cc))
* implement Apache Kafka event streaming (Session 2) ([c6e98c3](https://github.com/alovladi007/AURORA-NAV/commit/c6e98c3c14ec3c27fbb6519ac72d8182af5c8e9a))
* implement critical operational components (Phase 1) ([f9fd788](https://github.com/alovladi007/AURORA-NAV/commit/f9fd78813f20871f4e73990833acbd38f137adf0))
* implement Doppler effect simulation (final missing comm module) ([4164c31](https://github.com/alovladi007/AURORA-NAV/commit/4164c315ab248175f40c3cbb11d74ce3a203dd43))
* implement full 15-state EKF sensor fusion (P0 - was placeholder) ([28fb491](https://github.com/alovladi007/AURORA-NAV/commit/28fb4916a0de470b010e788c38f04b1280ffdb48))
* implement Istio service mesh with mTLS (Session 3) ([ac35a47](https://github.com/alovladi007/AURORA-NAV/commit/ac35a479aded040c6a328369911dfd699369eccd))
* implement Kong API Gateway (Session 4) ([65562d9](https://github.com/alovladi007/AURORA-NAV/commit/65562d9557f3dd77c344120ec947b3754b7abc84))
* implement microservices architecture (Session 1) ([59805c0](https://github.com/alovladi007/AURORA-NAV/commit/59805c09ffd73b979086da1772fb34aa068cc833))
* implement MinIO data lake + Iceberg (Session 6) ([565ad99](https://github.com/alovladi007/AURORA-NAV/commit/565ad995ef0c623a33121a19b4033ba3a3268dd7))
* implement Phase 2 - Complete simulation engine with multi-sensor models ([73785dc](https://github.com/alovladi007/AURORA-NAV/commit/73785dcc14d751e1db226b139c768f2d3f3749e1))
* implement Phase 3 - Advanced navigation tools and analytics ([12d95c1](https://github.com/alovladi007/AURORA-NAV/commit/12d95c15af797437db75d0438ec3a229dc2315f6))
* implement Phase 4 - Cross-domain undersea communications simulation ([fc6976e](https://github.com/alovladi007/AURORA-NAV/commit/fc6976ed1e441191e993e550d424ae4536debf1a))
* implement Phase 5 - Advanced communications (OFDM, MAC, Spectrum, RF Relay) ([d676a63](https://github.com/alovladi007/AURORA-NAV/commit/d676a63aa7f83abaccc0cd29b2750bb2892df076))
* implement Phase 6 - Mission Planning, Multi-AUV Networks & Ocean Environment ([3833d08](https://github.com/alovladi007/AURORA-NAV/commit/3833d087e032b3b5e60e23521370ad0915f134cc))
* implement Sessions 8-15 - complete enterprise stack ([db57757](https://github.com/alovladi007/AURORA-NAV/commit/db5775752ffe11ac825dc3a9c1a827dda045a77e))
* implement TimescaleDB for sensor data (Session 5) ([0f90b73](https://github.com/alovladi007/AURORA-NAV/commit/0f90b739068fb064abed6f5186ee7aed153e2cfe))
* implement WebSocket consumer for live simulation updates (Phase 1-3/9) ([caea8ab](https://github.com/alovladi007/AURORA-NAV/commit/caea8ab556af3765761ee15697ac3b06b711e9a5))
* initial scaffolding of AURORA-NAV Enterprise platform ([7a3d051](https://github.com/alovladi007/AURORA-NAV/commit/7a3d0518bc1b2c4776e22b4a95e62bf2c63cf306))
* Monte Carlo page on real batch engine + 5 physics bugs fixed en route ([1f8668f](https://github.com/alovladi007/AURORA-NAV/commit/1f8668ff3c330e060384bf0dc5ad016273d86a3d))
* org settings, waypoint file import, and run comparison (G1-G3) ([999c6ed](https://github.com/alovladi007/AURORA-NAV/commit/999c6eded2bb45b940eab913eba7eac9c35d95ce))
* pre-fill demo credentials on login (demo-mode convenience) ([db133d1](https://github.com/alovladi007/AURORA-NAV/commit/db133d10105d9bc17f3a262b9c260df965323bc8))
* wire 4 simulation pages to backend APIs (Phase 1-2/9) ([95b8a75](https://github.com/alovladi007/AURORA-NAV/commit/95b8a752bfd6976c336127b62d6ee7d5754fb9df))

### 🐛 Bug Fixes

* backend boot crash — implement 5 missing sim functions + 6 latent bugs ([0bea985](https://github.com/alovladi007/AURORA-NAV/commit/0bea9855bea31c6e0a558eff90d2564f866f0a34))
* comms demo crashes — MAC hit wrong endpoint; spectrum/relay/fec read phantom keys ([095407a](https://github.com/alovladi007/AURORA-NAV/commit/095407a2fd6ff5b99142a06132260ce6107b9324))
* connect simulation pages to real backend APIs ([36cada5](https://github.com/alovladi007/AURORA-NAV/commit/36cada5fe5e8edc80f4fe3a2bcd8a283779780e7))
* demo-page crash (undefined.toFixed) + missing static assets ([3329cd9](https://github.com/alovladi007/AURORA-NAV/commit/3329cd9bc9fe04bd819fef347777a13ae086c2b3))
* frontend Docker build — install devDependencies for Next.js build ([08dbb62](https://github.com/alovladi007/AURORA-NAV/commit/08dbb622893aee41209bf9f53b6ab7515549e9fb))
* frontend now compiles — production build green (34/34 pages) ([a829223](https://github.com/alovladi007/AURORA-NAV/commit/a829223eaf3fa6d28e7ba49397ab8ef47d22c1a8))
* live-stack bugs — Celery producer broker + clobbered simulation type ([446af05](https://github.com/alovladi007/AURORA-NAV/commit/446af057cf55f0dea1e5e544b945275074e067f7))
* ML endpoints 500'd untrained + CORS masked every unhandled error ([ba519d6](https://github.com/alovladi007/AURORA-NAV/commit/ba519d6094dcff9e11b61d6f109c7e0f2790b188))
* nav showed logged-out state after refresh + API Docs pointed at dead port ([d4d4f75](https://github.com/alovladi007/AURORA-NAV/commit/d4d4f75482bfe74c2079932bd76383893189a520))
* pass API URL to frontend as Docker build arg (NEXT_PUBLIC_* bakes at build) ([9de85d9](https://github.com/alovladi007/AURORA-NAV/commit/9de85d940db4dc1b7279ad14af2b71b601b6b0ad))
* Phase 0 complete - fixes 5-6/6 API URLs and missing routes (P0-5, P1-5, P1-6) ([f719f14](https://github.com/alovladi007/AURORA-NAV/commit/f719f14b66d5b81221d62cf4f965cb0dd1b23b64))
* Phase 0 critical fixes (P0-1 through P0-6) - fixes 1-4/6 ([00c4344](https://github.com/alovladi007/AURORA-NAV/commit/00c4344bcb6a0d7e375830c48ffd93256ed00417))
* relative API paths hit the frontend's own origin (500 on dashboard) ([9a7d15a](https://github.com/alovladi007/AURORA-NAV/commit/9a7d15ae26b39ac1dbebf07149072b2be0e5cb5d))
* update .gitignore to not block frontend/src/lib/ source files ([ec45a1d](https://github.com/alovladi007/AURORA-NAV/commit/ec45a1d806116d945e4ca06f6cbe74c7f75dd2bf))
* white page after login — redirect targeted nonexistent /dashboard route ([891917e](https://github.com/alovladi007/AURORA-NAV/commit/891917ee03fe31836a176ac51094448a10b98523))

### 📚 Documentation

* add brutal reality check - code vs deployment status ([a3f3aa0](https://github.com/alovladi007/AURORA-NAV/commit/a3f3aa0097ca7f38db6b9a445dc27b5fd77afccc))
* add comprehensive enterprise scaling roadmap ([4b37033](https://github.com/alovladi007/AURORA-NAV/commit/4b370337acec8bb013f415128a18cc39233c7356))
* add comprehensive implementation status ([a292f38](https://github.com/alovladi007/AURORA-NAV/commit/a292f38c189ca7af5ccfeec76517d647ccdca428))
* add comprehensive platform production readiness analysis ([f82bc12](https://github.com/alovladi007/AURORA-NAV/commit/f82bc12303686cad292dc7c353dff1fea7a3418e))
* add comprehensive production deployment guide ([3d76fb7](https://github.com/alovladi007/AURORA-NAV/commit/3d76fb78353194816275e4bd8ce85e5dfd3189f5))
* add comprehensive session prompts for enterprise scaling ([e2594dc](https://github.com/alovladi007/AURORA-NAV/commit/e2594dc1e58e73af3fbfb25bfab9a6c61db79f90))
* add comprehensive theory guides and API reference ([fc4a429](https://github.com/alovladi007/AURORA-NAV/commit/fc4a429fed7069999dd9fa278abb382d32327d0c))
* add comprehensive user guide for end users ([35daded](https://github.com/alovladi007/AURORA-NAV/commit/35daded6267632d9475c35d0dce433b150400c9d))
* add final achievement summary - 15/15 COMPLETE! 🎉 ([11fbd20](https://github.com/alovladi007/AURORA-NAV/commit/11fbd20db203dbd9907d8b3301264876ca901c9b))
* add verified full-stack build plan and master prompt ([e959d7d](https://github.com/alovladi007/AURORA-NAV/commit/e959d7dbafecdfd8d28812fec360d3800949deef))
* complete platform audit + honest README update ([9a4030f](https://github.com/alovladi007/AURORA-NAV/commit/9a4030f725850a1d556c23315216897fcaecf426))
* comprehensive platform gap analysis and implementation plan ([314c9bd](https://github.com/alovladi007/AURORA-NAV/commit/314c9bd01a0e7f66bcc9a944f8a88627995e2dc7))
* MAJOR UPDATE - honest README reflecting true platform status ([308d58b](https://github.com/alovladi007/AURORA-NAV/commit/308d58baf57b1cc8ee382ffced9c2ed9d28b0b81))
* record executed implementation plan and critical boot-crash discovery ([4b7687e](https://github.com/alovladi007/AURORA-NAV/commit/4b7687ed0e188d2fd31d4614869854c56500675d))
* update build plan with completed P1/P2 items (members, audit, results, indexes) ([a2eb3c1](https://github.com/alovladi007/AURORA-NAV/commit/a2eb3c17a677da881c577016c51f9ac0bf60e1e4))
* update README to reflect 100% integration completion ([3d6e2cc](https://github.com/alovladi007/AURORA-NAV/commit/3d6e2ccc2135d47c45f050a1d717851d90b46987))
* update README to reflect documentation and testing progress ([22e9728](https://github.com/alovladi007/AURORA-NAV/commit/22e9728b408574a14bec8c01f06276357d2d7f22))
* update README with accurate implementation status ([bc33975](https://github.com/alovladi007/AURORA-NAV/commit/bc33975f887c8bf69384703051ae10ce9db53e16))
* update README with comprehensive implementation status ([04d579c](https://github.com/alovladi007/AURORA-NAV/commit/04d579c1c599fee89e364c04454b4027a5c1a762))
* update README with final implementation status ([403c054](https://github.com/alovladi007/AURORA-NAV/commit/403c05454f4a2fc604eba6a900e2c044c59b67ef))

### ♻️ Code Refactoring

* consolidate to modular monolith architecture (Phase 2 complete) ([268f350](https://github.com/alovladi007/AURORA-NAV/commit/268f350cc7d96f5d15841db32cab7c6e5e5560cf))
* remove demo data and rename demos to simulations ([3971dd3](https://github.com/alovladi007/AURORA-NAV/commit/3971dd3e2cc2815c64b450f2d37b4331380b15c5))

### ✅ Tests

* add comprehensive API integration and communications tests ([2750483](https://github.com/alovladi007/AURORA-NAV/commit/2750483234c1a091fbeefd6eabd0bb6f9fd75e44))
* add coverage for EKF fusion, Doppler, and mission validation (P2) ([c0e377e](https://github.com/alovladi007/AURORA-NAV/commit/c0e377ee89bb9842acf41c35fb9e042a81fc2a88))
* repair legacy suite — 116/116 tests now pass ([6d507aa](https://github.com/alovladi007/AURORA-NAV/commit/6d507aa0dce720930cb10492c7818654fb01fba5))

### 👷 CI/CD

* fix Release workflow failing on every push to main ([22553b5](https://github.com/alovladi007/AURORA-NAV/commit/22553b5544276c7238e929879e1e7a4ddf8553b8))

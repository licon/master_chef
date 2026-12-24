# 部署（子路径方式，仓库内不含域名）

1. `cp deploy/deploy.env.example deploy/deploy.env` 并按服务器修改（该文件不入库）。
2. `./deploy/render.sh` 渲染出 `deploy/out/master_chef.nginx.conf` 与 `master_chef.service`（需 `envsubst`，来自 gettext）。
3. nginx：把 `master_chef.nginx.conf` 放到 `/etc/nginx/snippets/`，在你的域名 `server {}` 内 `include`，再 `nginx -t && nginx -s reload`。
4. 后端：`master_chef.service` 放到 `/etc/systemd/system/`，`systemctl enable --now master_chef`。
5. 前端：`./deploy/deploy.sh`（以 `VITE_BASE_PATH=$BASE_PATH/` 构建并发布到 `WEB_DIR`）。
6. 后端 `.env` 里设置 `FRONTEND_ORIGIN=<你的站点 origin>`。

路由：`$BASE_PATH/` 前端；`$BASE_PATH/api/*`、`$BASE_PATH/static/*`、`$BASE_PATH/healthz` 去掉 `$BASE_PATH` 前缀后转发后端（对外访问的都是带前缀的地址）。

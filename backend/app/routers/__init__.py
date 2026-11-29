"""业务路由汇总：供应商协办受控入口在前，通用资源路由兜底。

coop 路由提供固定前缀 /api/coop/...，必须排在通用 /api/{module} 之前，
否则固定路径会被动态路径抢先匹配。
"""
from __future__ import annotations

from app.routers import coop, resource

ROUTERS = [coop, resource]

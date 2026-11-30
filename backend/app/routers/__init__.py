"""业务路由汇总：所有模块共用一套资源路由，由领域服务完成分派。"""
from __future__ import annotations

from app.routers import business, resource

# 业务路由含 /api/business 固定前缀，必须先于通用资源路由注册，
# 否则 /api/business/<名称> 会被 /api/{module}/{entry_id} 抢先匹配。
ROUTERS = [business, resource]

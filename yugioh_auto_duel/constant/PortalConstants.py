'''
传送门决斗相关
'''

from constant import DuelConstants
from util import CommonUtils


portal_logo_dir = 'img/guojifu/duel/portal logos/'

portal_img = CommonUtils.build_img_path('portal', portal_logo_dir)
portal_duel_img = CommonUtils.build_img_path('portalDuel', DuelConstants.duel_logo_dir)
# 不同版本的普通“决斗”按钮均可出现在传送门页，不能只依赖旧的整块按钮截图。
portal_duel_imgs = (portal_duel_img,) + tuple(
    CommonUtils.build_img_path(f'duel {index:02d}', DuelConstants.duel_logo_dir)
    for index in range(1, 6)
)
# 最终决斗选项只用于准备阶段，不能作为已返回传送门页面的依据。
portal_auto_duel_imgs = tuple(
    CommonUtils.build_img_path(f'auto duel {index:02d}', DuelConstants.duel_logo_dir)
    for index in range(1, 6)
)
insufficient_items_img = CommonUtils.build_img_path('insufficient_items', portal_logo_dir)


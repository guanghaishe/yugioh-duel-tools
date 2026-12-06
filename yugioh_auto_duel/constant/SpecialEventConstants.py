'''
特殊事件决斗相关
'''
import os

from util import CommonUtils


event_logo_dir = 'img/guojifu/event/event logos/'
special_event_logo_dir = 'img/guojifu/event/special event logos/'
special_event_logo_duel_dir = 'img/guojifu/event/special event duel logos/'

level_40_img = CommonUtils.build_img_path('level_40', special_event_logo_duel_dir)
level_60_img = CommonUtils.build_img_path('level_60', special_event_logo_duel_dir)
partner_img = CommonUtils.build_img_path('partner', special_event_logo_duel_dir)
select_role_and_deck_img = CommonUtils.build_img_path('selectRoleAndDeck', special_event_logo_duel_dir)
appear_img = CommonUtils.build_img_path('appear', special_event_logo_dir)
goto_activity_img = CommonUtils.build_img_path('goto_activity', special_event_logo_dir)
goto_appearance_location_img = CommonUtils.build_img_path(
    'goto_appearance_location', special_event_logo_dir
)


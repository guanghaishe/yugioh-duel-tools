'''
特殊事件决斗相关
'''
import os

from util import CommonUtils


rescue_duel_logo_dir = 'img/guojifu/event/rescue duel logos/'


event_img = CommonUtils.build_img_path('event', rescue_duel_logo_dir)
duel_img = CommonUtils.build_img_path('duel', rescue_duel_logo_dir)
# 让它立刻出现
appear_immediately_img = CommonUtils.build_img_path('appear immediately', rescue_duel_logo_dir)
# Generic no-boss instruction; excludes the event-specific level range.
find_boss_instruction_img = CommonUtils.build_img_path('find_boss_instruction', rescue_duel_logo_dir)
# 使用
use_img = CommonUtils.build_img_path('use', rescue_duel_logo_dir)
# 召唤说明中的通用“高等级”，不绑定当前活动的物品名称或图标。
high_level_summon_img = CommonUtils.build_img_path('high_level_summon', rescue_duel_logo_dir)
# 出现了
appeared_img = CommonUtils.build_img_path('appeared', rescue_duel_logo_dir)
# 救援决斗
rescue_duel_img = CommonUtils.build_img_path('rescue duel', rescue_duel_logo_dir)
# 救援栏目标题及说明：底部“救援决斗”按钮未露出时共同确认页面归属。
rescue_section_header_img = CommonUtils.build_img_path('rescue_section_header', rescue_duel_logo_dir)
rescue_section_description_img = CommonUtils.build_img_path('rescue_section_description', rescue_duel_logo_dir)
# 支持物品弹窗标题（不读取额外入口的名称或可用状态）
support_items_header_img = CommonUtils.build_img_path('support_items_header', rescue_duel_logo_dir)
# 单行支持物品中的固定“决斗盘”名称，与可变的额外副本入口无关。
duel_disk_name_img = CommonUtils.build_img_path('duel_disk_name', rescue_duel_logo_dir)
# Positive foreground states; neither asset recognizes the variable own entry.
matching_text_img = CommonUtils.build_img_path('matching_text', rescue_duel_logo_dir)
matching_panel_corner_img = CommonUtils.build_img_path('matching_panel_corner', rescue_duel_logo_dir)
participants_header_img = CommonUtils.build_img_path('participants_header', rescue_duel_logo_dir)
# Click-required rescue result, before participants/Next (native captured cue).
completed_rescue_banner_img = CommonUtils.build_img_path('completed_rescue_banner', rescue_duel_logo_dir)
completed_raid_banner_img = CommonUtils.build_img_path('completed_raid_banner', rescue_duel_logo_dir)
# Completed battle evidence; combine the full Save Replay control with aligned Good.
completed_battle_replay_img = CommonUtils.build_img_path('completed_battle_replay', rescue_duel_logo_dir)


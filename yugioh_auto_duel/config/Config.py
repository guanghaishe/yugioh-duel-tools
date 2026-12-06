import configparser
import os

from constant.CardJewelConvertConstants import DEFAULT_RARITY, VALID_RARITIES


class Config:

    # 是否进行特殊事件决斗
    if_special_event_duel = False
    special_event_duel_return_world_idx = 1
    portal_duel_return_world_idx = 1
    portal_duel_return_to_world = True
    portal_duel_return_every = 1
    duelist_road_switch_area = True
    duelist_road_laps_before_switch = 2
    rescue_duel_summons_per_rescue = 1
    rescue_duel_use_duel_disk = False
    portal_duel_clean_passer_on_insufficient_items = True
    passer_duel_return_world_idx = 1
    passer_duel_first_run_timeout_minutes = 45
    passer_duel_subsequent_run_timeout_minutes = 15
    duel_type = "passer_duel"
    duel_times = 1000
    use_duel_orb = False
    duel_orb_count = 1
    yugioh_auto_duel_feishu_webhook_url = ""
    card_convert_rarity = DEFAULT_RARITY


    def __init__(self, config_file_path=None):
        # 配置文件路径
        config_dir = os.path.dirname(__file__)
        local_path = os.path.join(config_dir, 'config.local.txt')
        self.config_file_path = config_file_path or (
            local_path if os.path.isfile(local_path) else os.path.join(config_dir, 'config.txt')
        )

        self.if_special_event_duel = False
        self.special_event_duel_return_world_idx = 1
        self.portal_duel_return_world_idx = 1
        self.portal_duel_return_to_world = True
        self.portal_duel_return_every = 1
        self.rescue_duel_summons_per_rescue = 1
        self.rescue_duel_use_duel_disk = False
        self.portal_duel_clean_passer_on_insufficient_items = True
        self.passer_duel_return_world_idx = 1
        self.passer_duel_first_run_timeout_minutes = 45
        self.passer_duel_subsequent_run_timeout_minutes = 15
        self.duel_type = "passer_duel"
        self.duel_times = 1000
        self.use_duel_orb = False
        self.duel_orb_count = 1
        self.yugioh_auto_duel_feishu_webhook_url = ""
        self.card_convert_rarity = DEFAULT_RARITY

        # 创建配置解析器
        config = configparser.ConfigParser()

        # 读取配置文件
        config.read(self.config_file_path, encoding='utf-8')

        # 从配置文件中获取变量的值，并赋值给类变量
        if 'Settings' in config:
            for key in (
                'passer_duel_first_run_timeout_minutes',
                'passer_duel_subsequent_run_timeout_minutes',
            ):
                try:
                    minutes = config.getint('Settings', key, raw=True, fallback=0)
                    if minutes > 0:
                        setattr(self, key, minutes)
                except ValueError:
                    pass
            if 'if_special_event_duel' in config['Settings']:
                self.if_special_event_duel = config.getboolean('Settings', 'if_special_event_duel')
            if 'special_event_duel_return_world_idx' in config['Settings']:
                self.special_event_duel_return_world_idx = config.getint('Settings', 'special_event_duel_return_world_idx')
            if 'portal_duel_return_world_idx' in config['Settings']:
                self.portal_duel_return_world_idx = config.getint('Settings', 'portal_duel_return_world_idx')
            if 'portal_duel_return_to_world' in config['Settings']:
                self.portal_duel_return_to_world = config.getboolean(
                    'Settings', 'portal_duel_return_to_world'
                )
            if 'portal_duel_return_every' in config['Settings']:
                try:
                    interval = config.getint('Settings', 'portal_duel_return_every')
                    if interval > 0:
                        self.portal_duel_return_every = interval
                except ValueError:
                    pass
            try:
                self.duelist_road_switch_area = config.getboolean(
                    'Settings', 'duelist_road_switch_area', raw=True,
                    fallback=self.duelist_road_switch_area,
                )
            except ValueError:
                pass
            try:
                self.duelist_road_laps_before_switch = self.parse_duelist_road_laps(
                    config.get('Settings', 'duelist_road_laps_before_switch', raw=True,
                               fallback=self.duelist_road_laps_before_switch)
                )
            except ValueError:
                pass
            if 'portal_duel_clean_passer_on_insufficient_items' in config['Settings']:
                self.portal_duel_clean_passer_on_insufficient_items = config.getboolean(
                    'Settings', 'portal_duel_clean_passer_on_insufficient_items'
                )
            if 'rescue_duel_summons_per_rescue' in config['Settings']:
                try:
                    self.rescue_duel_summons_per_rescue = self.parse_rescue_summons(
                        config.get('Settings', 'rescue_duel_summons_per_rescue', raw=True)
                    )
                except ValueError:
                    pass
            if 'rescue_duel_use_duel_disk' in config['Settings']:
                try:
                    self.rescue_duel_use_duel_disk = config.getboolean(
                        'Settings', 'rescue_duel_use_duel_disk', raw=True
                    )
                except ValueError:
                    pass
            if 'passer_duel_return_world_idx' in config['Settings']:
                self.passer_duel_return_world_idx = config.getint('Settings', 'passer_duel_return_world_idx')
            if 'duel_type' in config['Settings']:
                self.duel_type = config.get('Settings', 'duel_type')
            if 'duel_times' in config['Settings']:
                self.duel_times = config.getint('Settings', 'duel_times')
            if 'use_duel_orb' in config['Settings']:
                self.use_duel_orb = config.getboolean('Settings', 'use_duel_orb')
            if 'duel_orb_count' in config['Settings']:
                self.duel_orb_count = config.getint('Settings', 'duel_orb_count')
            if 'yugioh_auto_duel_feishu_webhook_url' in config['Settings']:
                self.yugioh_auto_duel_feishu_webhook_url = config.get(
                    'Settings', 'yugioh_auto_duel_feishu_webhook_url'
                ).strip()
            if 'card_convert_rarity' in config['Settings']:
                rarity = config.get('Settings', 'card_convert_rarity').strip().upper()
                self.card_convert_rarity = (
                    rarity if rarity in VALID_RARITIES else DEFAULT_RARITY
                )

    @staticmethod
    def parse_duelist_road_laps(value):
        try:
            laps = int(str(value).strip())
            if laps > 0:
                return laps
        except ValueError:
            pass
        raise ValueError("决斗者之路切换区域的圈数必须是大于 0 的整数")

    @staticmethod
    def parse_rescue_summons(value):
        """Validate the persisted/UI summon count without truncating decimals."""
        count = int(str(value).strip())
        if count <= 0:
            raise ValueError("救援前召唤副本次数必须是大于 0 的整数")
        return count

    def save(self):
        """Write validated UI settings for restoration on the next launch."""
        rescue_summons = self.parse_rescue_summons(self.rescue_duel_summons_per_rescue)
        road_laps = self.parse_duelist_road_laps(self.duelist_road_laps_before_switch)
        config = configparser.ConfigParser()
        config.read(self.config_file_path, encoding='utf-8')
        if 'Settings' not in config:
            config['Settings'] = {}

        settings = config['Settings']
        settings['if_special_event_duel'] = str(self.if_special_event_duel)
        settings['special_event_duel_return_world_idx'] = str(self.special_event_duel_return_world_idx)
        settings['portal_duel_return_world_idx'] = str(self.portal_duel_return_world_idx)
        settings['portal_duel_return_to_world'] = str(self.portal_duel_return_to_world)
        settings['portal_duel_return_every'] = str(self.portal_duel_return_every)
        settings['duelist_road_switch_area'] = str(self.duelist_road_switch_area)
        settings['duelist_road_laps_before_switch'] = str(road_laps)
        settings['rescue_duel_summons_per_rescue'] = str(rescue_summons)
        settings['rescue_duel_use_duel_disk'] = str(self.rescue_duel_use_duel_disk)
        settings['portal_duel_clean_passer_on_insufficient_items'] = str(
            self.portal_duel_clean_passer_on_insufficient_items
        )
        settings['passer_duel_return_world_idx'] = str(self.passer_duel_return_world_idx)
        settings['passer_duel_first_run_timeout_minutes'] = str(
            self.passer_duel_first_run_timeout_minutes
        )
        settings['passer_duel_subsequent_run_timeout_minutes'] = str(
            self.passer_duel_subsequent_run_timeout_minutes
        )
        settings['duel_type'] = self.duel_type
        settings['duel_times'] = str(self.duel_times)
        settings['use_duel_orb'] = str(self.use_duel_orb)
        settings['duel_orb_count'] = str(self.duel_orb_count)
        settings['yugioh_auto_duel_feishu_webhook_url'] = (
            self.yugioh_auto_duel_feishu_webhook_url
        )
        settings['card_convert_rarity'] = (
            self.card_convert_rarity
            if self.card_convert_rarity in VALID_RARITIES
            else DEFAULT_RARITY
        )

        with open(self.config_file_path, 'w', encoding='utf-8') as config_file:
            config.write(config_file)



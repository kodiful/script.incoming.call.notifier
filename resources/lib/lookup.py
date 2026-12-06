# -*- coding: utf-8 -*-

import re
import os
import sys

from resources.lib.common import Common
from resources.lib.phonebook import PhoneBook
from resources.lib.history import History


def parse(uri):
    regexp = re.compile(r'(?:"(.*)"|(.*))\s*<(sip:(.*)@.*|.*)>')
    match = regexp.search(uri)
    if match is None:
        return None
    quoted_name, unquoted_name, address, sip_user = match.groups()
    return quoted_name or unquoted_name or sip_user or address


class Lookup(Common):

    def __init__(self):
        # seleniumのパス設定を取得
        path = Common.GET('selenium')
        # 設定をチェック
        if os.path.isdir(path):
            # パスを追加
            sys.path.append(os.path.join(path, '..'))
        self.driver = None

    def get_driver(self):
        try:
            from selenium import webdriver
            from selenium.common.exceptions import InvalidSessionIdException, NoSuchWindowException
        except ImportError:
            return None
        driver = self.driver
        if driver:
            try:
                if driver.window_handles:
                    return driver
            except (InvalidSessionIdException, NoSuchWindowException):
                pass
            self.driver = None
            try:
                driver.quit()
            except Exception as e:
                self.log(e)
        options = webdriver.ChromeOptions()
        driver = webdriver.Chrome(options=options)
        driver.minimize_window()
        self.driver = driver
        return driver

    def search(self, key):
        try:
            # webdriverを取得
            driver = self.get_driver()
            if driver:
                # 電話番号検索
                url = Common.GET('url')  # "https://www.telnavi.jp/phone/{key}"
                xpath = Common.GET('xpath')  # "//*[@id='contents_t']/h1"
                regexp = Common.GET('regexp')  # "電話番号[0-9-/]+は(.+)です"
                if url and xpath and regexp:
                    url = url.strip()
                    xpath = xpath.strip()
                    regexp = regexp.strip()
                    # ページ読み込み
                    driver.minimize_window()
                    driver.get(url.format(key=key))
                    # xpathに対応するテキストを抽出する
                    text = driver.find_element('xpath', xpath).text
                    # スクレイピング
                    match = re.match(regexp, text)
                    if match:
                        name = match.group(1)
                    else:
                        # 正規表現にマッチしない
                        name = None
                else:
                    # url, xpath, regexpが設定されていない
                    name = None
            else:
                # webdriverがない
                name = None
        except Exception as e:
            name = None
            Common.log(e)
        return name

    def lookup(self, uri):
        name = None
        key = parse(uri)
        # 0で始まって9桁以上ある場合は電話番号として先ず電話帳、次にキャッシュ、最後にウェブを検索
        if re.compile('^0[0-9]{8,}').search(key):
            # 電話帳を検索
            name = PhoneBook().lookup(key)
            if name is None:
                # キャッシュを検索
                cache = PhoneBook(cache=True)
                name = cache.lookup(key)
                if name is None:
                    # ウェブを検索
                    name = self.search(key)
                    if name:
                        # キャッシュに追加
                        cache.update(key, name or 'n/a')
                elif name == 'n/a':
                    name = None
        # 以下は
        # http://www.ttc.or.jp/jp/document_list/pdf/j/STD/JJ-90.22v1.1.pdf
        # による
        elif key == 'Anonymous':
            # ユーザ拒否のため通知不可
            name = Common.STR(32908)
        elif key == 'Coin line/payphone':
            # 公衆電話発信のため通知不可
            name = Common.STR(32909)
        elif key == 'Unavailable':
            # 通知可能な情報が存在しない
            name = Common.STR(32910)
        elif key == 'Interaction with other service':
            # サービス競合のため通知不可
            name = Common.STR(32910)
        # 検索結果
        name = name or key or uri
        # 履歴に追加
        History().append(uri, key or 'n/a', name or 'n/a')
        return name, key

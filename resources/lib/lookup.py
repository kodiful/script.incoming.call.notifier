# -*- coding: utf-8 -*-

import re
import sys

from pathlib import Path

from resources.lib.common import Common
from resources.lib.phonebook import PhoneBook
from resources.lib.history import History

# seleniumのパス設定を取得
path = Path(Common.GET('selenium'))
# 設定をチェック
if path.is_dir() and path.name == 'selenium':
    # パスを追加してインポート
    sys.path.append(str(path.parent))
    from selenium import webdriver
    from selenium.common.exceptions import InvalidSessionIdException, NoSuchWindowException, NoSuchElementException


class Lookup(Common):

    def __init__(self):
        self._driver = None

    def _parse(self, uri):
        regexp = re.compile(r'(?:"(.*)"|(.*))\s*<(sip:(.*)@.*|.*)>')
        match = regexp.search(uri)
        if match is None:
            return None
        quoted_name, unquoted_name, address, sip_user = match.groups()
        return quoted_name or unquoted_name or sip_user or address

    def _get_driver(self):
        # seleniumがインポートされていない場合
        if 'selenium' not in sys.modules:
            return None
        # 既存のdriverが有効か確認
        driver = self._driver
        if driver:
            try:
                if driver.window_handles:
                    return driver
            except (InvalidSessionIdException, NoSuchWindowException):
                pass
            self._driver = None
            try:
                driver.quit()
                self._driver = None
            except Exception as e:
                self.log(e)
        # 新しいdriverを作成
        options = webdriver.ChromeOptions()
        driver = webdriver.Chrome(options=options)
        driver.minimize_window()
        self._driver = driver
        return driver

    def _shutdown(self):
        driver = self._driver
        if driver:
            try:
                driver.quit()
                self._driver = None
            except Exception as e:
                self.log(e)

    def _search(self, key):
        try:
            # webdriverを取得
            driver = self._get_driver()
            if driver:
                # 電話番号検索
                url = self.GET('url')        # "https://www.telnavi.jp/phone/{key}"
                xpath = self.GET('xpath')    # "//*[@id='contents_t']/h1"
                regexp = self.GET('regexp')  # "電話番号[0-9-/]+は(.+)です"
                if url and xpath and regexp:
                    url = url.strip()
                    xpath = xpath.strip()
                    regexp = regexp.strip()
                    # ページ読み込み
                    driver.minimize_window()
                    driver.get(url.format(key=key))
                    # xpathに対応する要素を抽出する
                    elem = driver.find_element('xpath', xpath)
                    # スクレイピング
                    match = re.match(regexp, elem.text)
                    if match:
                        name = match.group(1)
                    else:
                        # 正規表現にマッチしない
                        name = None
                        self.log('Regexp does not match for text: %s' % elem.text)
                else:
                    # url, xpath, regexpが設定されていない
                    name = None
            else:
                # webdriverがない
                name = None
        except NoSuchElementException as e:
            # xpathに対応する要素が見つからない
            name = None
            self.log('XPath does not match any element: %s' % url)
        except Exception as e:
            name = None
            self.log(e)
        return name

    def _lookup(self, remoteUri):
        name = None
        remote = self._parse(remoteUri)
        # 0で始まって9桁以上ある場合は電話番号として先ず電話帳、次にキャッシュ、最後にウェブを検索
        if re.compile('^0[0-9]{8,}').search(remote):
            # 電話帳を検索
            name = PhoneBook().lookup(remote)
            if name is None:
                # キャッシュを検索
                cache = PhoneBook(cache=True)
                name = cache.lookup(remote)
                if name is None:
                    # ウェブを検索
                    name = self._search(remote)
                    if name:
                        # キャッシュに追加
                        cache.update(remote, name or 'n/a')
                elif name == 'n/a':
                    name = None
        # 以下は
        # http://www.ttc.or.jp/jp/document_list/pdf/j/STD/JJ-90.22v1.1.pdf
        # による
        elif remote == 'Anonymous':
            # ユーザ拒否のため通知不可
            name = self.STR(32908)
        elif remote == 'Coin line/payphone':
            # 公衆電話発信のため通知不可
            name = self.STR(32909)
        elif remote == 'Unavailable':
            # 通知可能な情報が存在しない
            name = self.STR(32910)
        elif remote == 'Interaction with other service':
            # サービス競合のため通知不可
            name = self.STR(32910)
        # 検索結果
        name = name or remote or remoteUri
        # 履歴に追加
        History().append(remoteUri, remote or 'n/a', name or 'n/a')
        return name, remote

    def parse(self, remoteUri, localUri):
        # remoteUri: <sip:0120102030@127.0.0.1>
        # localUri: <sip:5@127.0.0.1>
        name, remote = self._lookup(remoteUri)
        local = self._parse(localUri)
        return name, remote, local

    def shutdown(self):
        self._shutdown()


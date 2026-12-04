# 更新日志

按版本记录用户能感受到的变化。0.5.5 之前的改动见 git 历史。

## Unreleased

暂无。

## 0.5.6

- 歌曲多了 `genre_name` 字段，把流派代码翻成文字：所有歌曲列表都能用 `--fields` 点名，`export` 也带着它。
- 码表存在数据目录的 `genres.json`，从内置的 20 种流派起步，用着用着自己补齐：遇到新代码时，查一首带这个代码的歌的详情。
- 内置码表新增 Blues、Country、Latin、World Music、Indie、Soul 六种。

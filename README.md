# 雾载（fogload）

动态二进制取证观测仓：静态扫读失败面 + 动态调试迹 + 荷载还原 + 关键点合取。

## 端口

- 观测页 http://127.0.0.1:9600
- 控制面 http://127.0.0.1:14600

## 起栈

```bash
cd claude-workspace/fogload/source
docker compose down -v
docker compose up -d --build
```

## 0-1

1. 样本目录能看到晨雾 / 夜雾
2. 静态扫读：明文未出现（失败面成立）
3. 动态调试迹 / 荷载还原 / 关键点对读通过
4. 抽取合取总评通过；页面无原始结构包

#!/usr/bin/env python3
# -*- coding:utf-8 -*-
import time
import os
from multiprocessing import Pool, cpu_count
from netmiko import Netmiko
from netmiko.exceptions import NetMikoTimeoutException, NetMikoAuthenticationException
from beilu_devices import devices
from mail import send_backup_report
# ===================== 多台华为设备配置信息 =====================
# devices = [
#     {
#         'host': '192.168.58.214',  # 设备1 IP
#         'username': 'admin',  # 登录用户名
#         'password': 'admin@123',  # 登录密码
#         'device_type': 'huawei_telnet',  # 华为Telnet（SSH用 'huawei'）
#         # 'secret': 'admin@123',      # 华为特权模式密码（如有需要则取消注释）
#     },
#     {
#         'host': '192.168.58.215',  # 设备2 IP（示例）
#         'username': 'admin',
#         'password': 'admin@123',
#         'device_type': 'huawei_telnet',
#     },
#     {
#         'host': '192.168.58.201',  # 设备2 IP（示例）
#         'username': 'admin',
#         'password': 'admin@123',
#         'device_type': 'huawei_telnet',
#     },
#     {
#         'host': '192.168.58.1',  # 设备3 IP（示例）
#         'username': 'lyq',
#         'password': 'admin@123',
#         'device_type': 'huawei_telnet',
#     },
#     # {
#     #     'host': '192.168.58.201',  # 设备3 IP（示例，SSH连接）
#     #     'username': 'admin',
#     #     'password': 'admin@123',
#     #     'device_type': 'huawei',  # 华为SSH
#     # }
# ]

# ===================== 重试配置 =====================
MAX_RETRIES = 2      # 失败后最多重试次数（不含首次，即最多共 3 次尝试）
RETRY_DELAY = 3      # 重试前等待秒数


# ===================== 备份目录（当前目录下的 backups） =====================
def get_backup_dir():
    """获取 backup 目录路径，不存在则创建"""
    script_dir = os.path.dirname(os.path.abspath(__file__))
    backup_dir = os.path.join(script_dir, "backups")
    os.makedirs(backup_dir, exist_ok=True)
    return backup_dir


# ===================== 结果保存函数（Windows TXT兼容） =====================
def save_result_to_file(device_ip, content):
    """
    将设备执行结果保存为TXT文件到 backups 目录，命名规则：设备IP_年月日时分秒.txt
    :param device_ip: 设备IP地址
    :param content: 要保存的执行结果内容
    """
    backup_dir = get_backup_dir()
    # 生成时间戳（无特殊字符，兼容Windows）
    timestamp = time.strftime("%Y%m%d%H%M%S", time.localtime())
    # 拼接文件名（保存在 backups 目录内）
    filename = os.path.join(backup_dir, f"{device_ip}_{timestamp}.txt")

    # 保存文件（UTF-8编码，Windows记事本可正常打开）
    try:
        with open(filename, 'w', encoding='utf-8') as f:
            f.write(f"===== 华为设备 {device_ip} 执行结果 =====\n")
            f.write(f"执行时间：{time.strftime('%Y-%m-%d %H:%M:%S', time.localtime())}\n")
            f.write("=" * 60 + "\n\n")
            f.write(content)
        print(f"✅ 设备 {device_ip} 结果已保存：{os.path.abspath(filename)}")
    except Exception as e:
        print(f"❌ 设备 {device_ip} 保存文件失败：{str(e)}")


# ===================== 设备执行函数 =====================
def execute_huawei_commands(device):
    """
    连接华为设备并执行指定命令
    :param device: 设备连接信息字典
    :return: 执行成功返回结果字符串，失败返回None
    """
    device_ip = device['host']
    result = ""

    try:
        # 1. 连接华为设备
        print(f"\n🔌 正在连接华为设备：{device_ip}")
        net_connect = Netmiko(**device)

        # 2. 执行display current-configuration命令（核心判断点）
        result += "===== display current-configuration 结果=====\n"
        display_cu = net_connect.send_command("display current-configuration",read_timeout=90)
        # 验证命令执行结果（非空且无明显错误提示）
        if not display_cu or "Error" in display_cu or "Unrecognized" in display_cu:
            raise Exception("display current-configuration 命令执行返回无效结果")
        result += display_cu + "\n\n"

        # 3. 断开连接
        net_connect.disconnect()
        print(f"✅ 华为设备 {device_ip} 执行完成")
        return result  # 执行成功，返回结果

    except NetMikoTimeoutException:
        print(f"❌ 设备 {device_ip} 连接超时（Telnet/SSH端口未开或网络不通）！")
    except NetMikoAuthenticationException:
        print(f"❌ 设备 {device_ip} 认证失败（用户名/密码错误）！")
    except Exception as e:
        print(f"❌ 设备 {device_ip} 执行出错：{str(e)}")

    # 所有失败场景都返回None
    return None


def process_single_device(device):
    """
    单设备处理入口：执行命令并在成功时保存到 backups 目录
    失败时自动重试 MAX_RETRIES 次，每次重试前等待 RETRY_DELAY 秒
    供多进程 Pool 调用
    """
    device_ip = device['host']
    for attempt in range(MAX_RETRIES + 1):
        if attempt > 0:
            print(f"🔄 设备 {device_ip} 第 {attempt + 1} 次尝试（重试 {attempt}/{MAX_RETRIES}）...")
            time.sleep(RETRY_DELAY)

        dev_result = execute_huawei_commands(device)
        if dev_result is not None:
            save_result_to_file(device_ip, dev_result)
            return True

    print(f"❌ 设备 {device_ip} 执行失败（已重试 {MAX_RETRIES} 次），不保存文件")
    return False


# ===================== 主程序入口 =====================
if __name__ == "__main__":
    print("🚀 开始批量执行华为设备配置（多进程）...")
    print(f"📌 待执行设备数量：{len(devices)}")

    # 确保 backups 目录存在
    backup_dir = get_backup_dir()
    print(f"📁 备份将保存到：{os.path.abspath(backup_dir)}")

    # 使用多进程（进程数取 min(设备数, CPU核数*2)，避免过多并发）
    workers = min(len(devices), max(4, cpu_count() * 2))
    print(f"🔧 使用 {workers} 个进程并行执行")

    with Pool(processes=workers) as pool:
        results = pool.map(process_single_device, devices)

    success_count = sum(1 for r in results if r)
    failed_devices = [dev['host'] for dev, r in zip(devices, results) if not r]

    print(f"\n🎉 所有华为设备处理完成！成功：{success_count}/{len(devices)}")

    # 发送备份结果邮件
    send_backup_report(
        to_email="liyq@beilu.com.cn",
        success_count=success_count,
        total_count=len(devices),
        failed_devices=failed_devices,
        backup_dir=os.path.abspath(backup_dir),
    )
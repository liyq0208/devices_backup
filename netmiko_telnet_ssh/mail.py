#!/usr/bin/env python3
# -*- coding:utf-8 -*-
"""
备份结果邮件通知模块
执行完备份后，将结果发送至指定邮箱
"""
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from email.header import Header
import time


# ===================== 邮件服务器配置 =====================
SMTP_SERVER = "mail.beilu.com.cn"
SMTP_PORT = 25
SMTP_USER = "liyq@beilu.com.cn"
SMTP_PASSWORD = "Xch870208"
# 若端口 25 无法连接，可尝试 465(SSL) 或 587(STARTTLS)，并设置 USE_SSL = True
USE_SSL = False


def send_backup_report(to_email, success_count, total_count, failed_devices=None, backup_dir=None):
    """
    发送备份执行结果报告邮件
    :param to_email: 收件人邮箱
    :param success_count: 成功备份设备数
    :param total_count: 总设备数
    :param failed_devices: 失败设备 IP 列表（可选）
    :param backup_dir: 备份文件保存目录（可选）
    :return: 成功返回 True，失败返回 False
    """
    failed_devices = failed_devices or []
    run_time = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime())

    subject = f"[设备备份] 完成通知 - 成功 {success_count}/{total_count}"
    body = f"""
设备配置备份执行完成

执行时间：{run_time}
总设备数：{total_count}
成功备份：{success_count}
失败设备：{total_count - success_count}
"""
    if backup_dir:
        body += f"\n备份目录：{backup_dir}\n"
    if failed_devices:
        body += f"\n失败设备 IP 列表：\n" + "\n".join(f"  - {ip}" for ip in failed_devices)

    body = body.strip()

    try:
        msg = MIMEMultipart("alternative")
        msg["Subject"] = Header(subject, "utf-8")
        msg["From"] = SMTP_USER
        msg["To"] = to_email

        msg.attach(MIMEText(body, "plain", "utf-8"))

        if USE_SSL:
            server = smtplib.SMTP_SSL(SMTP_SERVER, SMTP_PORT)
        else:
            server = smtplib.SMTP(SMTP_SERVER, SMTP_PORT)
            server.ehlo()
            if SMTP_PORT == 587:
                server.starttls()

        server.login(SMTP_USER, SMTP_PASSWORD)
        server.sendmail(SMTP_USER, [to_email], msg.as_string())
        server.quit()

        print(f"✅ 备份结果已发送至：{to_email}")
        return True
    except Exception as e:
        print(f"❌ 发送邮件失败：{str(e)}")
        return False

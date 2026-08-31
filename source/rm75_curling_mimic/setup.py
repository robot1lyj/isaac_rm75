"""RM75 冰壶 Mimic 任务包的安装元数据。"""

from setuptools import find_packages, setup


setup(
    name="rm75-curling-mimic",
    version="0.1.0",
    packages=find_packages(),
    include_package_data=True,
    description="Isaac Lab 2.3.2 Mimic task contract for RM75 curling handle grasp",
    author="linyongjia",
    author_email="991348580@qq.com",
    license="Apache-2.0",
)

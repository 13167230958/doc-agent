"""入口模块: python -m doc_agent"""

import sys

from doc_agent.cli import main


if __name__ == "__main__":
    config_path = None
    # 支持 --config 参数
    args = sys.argv[1:]
    if args and args[0] == "--config" and len(args) > 1:
        config_path = args[1]

    main(config_path)

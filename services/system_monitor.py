import psutil


class SystemMonitor:

    @staticmethod
    def get_metrics():
        memory = psutil.virtual_memory()

        return {
            "cpu_percent": psutil.cpu_percent(interval=None),
            "ram_percent": memory.percent,
            "ram_used_gb": memory.used / (1024 ** 3),
            "ram_total_gb": memory.total / (1024 ** 3),
        }
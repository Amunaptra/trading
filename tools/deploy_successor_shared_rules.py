"""Protected refresh for exactly staged244/shared-read-only generation."""


def main():
    from tools import deploy_shared_initial_account as deployment
    deployment.LABEL='successor_shared_rules'
    deployment.main()


if __name__=='__main__':main()

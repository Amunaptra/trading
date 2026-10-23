"""Protected installation of exact263-stage/53-installed batch generation."""


def main():
    from tools import deploy_shared_initial_account as deployment
    deployment.LABEL='successor_parallel_batch'
    deployment.main()


if __name__=='__main__':main()

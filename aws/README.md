# Connect AWS

After this one-time setup, every change to `main` that passes its tests is saved
as two private Docker images in Amazon ECR. No AWS keys are stored in GitHub.
This stores images only; it does not put the shop online.

1. Find your repository's IDs. Open `https://api.github.com/repos/OWNER/REPO`
   and note `id` (repository) and `owner.id` (owner).
2. In the AWS console, pick a region, then open **CloudFormation > Create stack >
   With new resources** and upload [`github-ecr.yaml`](github-ecr.yaml).
3. Name the stack `local-shop`. For **GitHubRepo**, enter
   `OWNER@OWNER-ID/REPO@REPO-ID`, for example `octocat@123456/local-shop@456789`.
4. Confirm that it may create IAM resources, then create the stack.
5. Copy **RoleArn** from the stack's **Outputs** tab.
6. In GitHub, open **Settings > Secrets and variables > Actions > Variables** and add:
   - `AWS_ROLE_ARN`: the value you copied
   - `AWS_REGION`: your region, for example `us-east-1`
7. Open **Actions > CI > Run workflow**. The images then appear in Amazon ECR.

If the stack fails because the GitHub provider already exists, your account was
connected to GitHub before. Remove `GitHubProvider` from the template and use the
existing provider's ARN in `PushRole`.

ECR charges for storage. The template keeps only the 10 newest images of each part.
To undo everything, delete the images in ECR, then delete the stack.

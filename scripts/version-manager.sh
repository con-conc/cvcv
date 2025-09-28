#!/bin/bash
# Version management script for Docker images

set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(dirname "$SCRIPT_DIR")"
IMAGE_NAME="vibration-tracker"
REGISTRY="${REGISTRY:-}"

# Version file
VERSION_FILE="$PROJECT_ROOT/VERSION"
CHANGELOG_FILE="$PROJECT_ROOT/CHANGELOG.md"

# Functions
show_help() {
    cat << EOF
Docker Version Manager for Vibration Table Marker Tracking System

Usage: $0 <command> [options]

Commands:
    current                     Show current version
    list                       List all available versions
    bump <major|minor|patch>   Bump version and create new release
    tag <version>              Tag current state with specific version
    push <version>             Push version to registry
    pull <version>             Pull version from registry
    cleanup                    Remove old unused images
    rollback <version>         Rollback to previous version
    release <version>          Create a full release (build, tag, push)

Options:
    --registry <url>           Specify Docker registry
    --dry-run                  Show what would be done without executing
    --force                    Force operation even if risky

Examples:
    $0 current
    $0 bump minor
    $0 tag v1.2.3
    $0 push v1.2.3
    $0 release v1.2.3
    $0 rollback v1.2.2

EOF
}

get_current_version() {
    if [ -f "$VERSION_FILE" ]; then
        cat "$VERSION_FILE"
    else
        echo "0.1.0"
    fi
}

set_version() {
    local version=$1
    echo "$version" > "$VERSION_FILE"
    echo "Version set to: $version"
}

parse_version() {
    local version=$1
    # Remove 'v' prefix if present
    version=${version#v}

    IFS='.' read -r major minor patch <<< "$version"
    echo "$major $minor $patch"
}

bump_version() {
    local bump_type=$1
    local current_version
    current_version=$(get_current_version)

    read -r major minor patch <<< "$(parse_version "$current_version")"

    case $bump_type in
        major)
            ((major++))
            minor=0
            patch=0
            ;;
        minor)
            ((minor++))
            patch=0
            ;;
        patch)
            ((patch++))
            ;;
        *)
            echo "ERROR: Invalid bump type. Use major, minor, or patch"
            exit 1
            ;;
    esac

    local new_version="$major.$minor.$patch"
    echo "$new_version"
}

list_docker_versions() {
    echo "Available Docker images:"
    docker images "$IMAGE_NAME" --format "table {{.Tag}}\t{{.CreatedAt}}\t{{.Size}}" | head -20

    echo ""
    echo "Git tags:"
    git tag -l --sort=-version:refname | head -10
}

create_changelog_entry() {
    local version=$1
    local date
    date=$(date +%Y-%m-%d)

    if [ ! -f "$CHANGELOG_FILE" ]; then
        cat > "$CHANGELOG_FILE" << EOF
# Changelog

All notable changes to this project will be documented in this file.

## [$version] - $date

### Added
- Initial Docker containerization
- Version management system

EOF
    else
        # Add new entry at the top
        local temp_file
        temp_file=$(mktemp)
        {
            head -n 4 "$CHANGELOG_FILE"
            echo ""
            echo "## [$version] - $date"
            echo ""
            echo "### Added"
            echo "- Version $version release"
            echo ""
            tail -n +5 "$CHANGELOG_FILE"
        } > "$temp_file"
        mv "$temp_file" "$CHANGELOG_FILE"
    fi
}

build_and_tag() {
    local version=$1

    echo "Building version $version..."
    cd "$PROJECT_ROOT"
    ./scripts/build.sh "$version"

    # Tag with git
    if git rev-parse --is-inside-work-tree >/dev/null 2>&1; then
        echo "Creating git tag: v$version"
        git tag -a "v$version" -m "Release version $version"
    fi
}

push_to_registry() {
    local version=$1

    if [ -z "$REGISTRY" ]; then
        echo "ERROR: No registry specified. Set REGISTRY environment variable or use --registry"
        exit 1
    fi

    echo "Pushing version $version to registry $REGISTRY..."

    # Tag for registry
    docker tag "$IMAGE_NAME:$version" "$REGISTRY/$IMAGE_NAME:$version"
    docker tag "$IMAGE_NAME:dev-$version" "$REGISTRY/$IMAGE_NAME:dev-$version"
    docker tag "$IMAGE_NAME:jupyter-$version" "$REGISTRY/$IMAGE_NAME:jupyter-$version"

    # Push to registry
    docker push "$REGISTRY/$IMAGE_NAME:$version"
    docker push "$REGISTRY/$IMAGE_NAME:dev-$version"
    docker push "$REGISTRY/$IMAGE_NAME:jupyter-$version"

    # Push latest tags if this is the latest version
    if [ "$version" = "$(get_current_version)" ]; then
        docker tag "$IMAGE_NAME:$version" "$REGISTRY/$IMAGE_NAME:latest"
        docker push "$REGISTRY/$IMAGE_NAME:latest"
    fi

    # Push git tags
    if git rev-parse --is-inside-work-tree >/dev/null 2>&1; then
        git push origin "v$version"
    fi
}

cleanup_old_images() {
    echo "Cleaning up old Docker images..."

    # Remove untagged images
    docker image prune -f

    # Remove old versions (keep last 5)
    docker images "$IMAGE_NAME" --format "{{.Tag}}" | \
        grep -E '^[0-9]+\.[0-9]+\.[0-9]+$' | \
        sort -V | \
        head -n -5 | \
        while read -r tag; do
            echo "Removing old version: $tag"
            docker rmi "$IMAGE_NAME:$tag" "$IMAGE_NAME:dev-$tag" "$IMAGE_NAME:jupyter-$tag" 2>/dev/null || true
        done
}

rollback_version() {
    local target_version=$1

    echo "Rolling back to version $target_version..."

    # Check if version exists
    if ! docker images "$IMAGE_NAME:$target_version" --format "{{.Tag}}" | grep -q "^$target_version$"; then
        echo "ERROR: Version $target_version not found locally"
        echo "Available versions:"
        docker images "$IMAGE_NAME" --format "{{.Tag}}"
        exit 1
    fi

    # Update version file
    set_version "$target_version"

    # Tag as latest
    docker tag "$IMAGE_NAME:$target_version" "$IMAGE_NAME:latest"
    docker tag "$IMAGE_NAME:dev-$target_version" "$IMAGE_NAME:dev-latest"
    docker tag "$IMAGE_NAME:jupyter-$target_version" "$IMAGE_NAME:jupyter-latest"

    echo "Rolled back to version $target_version"
}

# Parse command line arguments
DRY_RUN=false
FORCE=false

while [[ $# -gt 0 ]]; do
    case $1 in
        --registry)
            REGISTRY="$2"
            shift 2
            ;;
        --dry-run)
            DRY_RUN=true
            shift
            ;;
        --force)
            FORCE=true
            shift
            ;;
        -h|--help)
            show_help
            exit 0
            ;;
        *)
            break
            ;;
    esac
done

COMMAND=$1
shift || true

# Execute commands
case $COMMAND in
    current)
        echo "Current version: $(get_current_version)"
        ;;

    list)
        list_docker_versions
        ;;

    bump)
        BUMP_TYPE=$1
        if [ -z "$BUMP_TYPE" ]; then
            echo "ERROR: Specify bump type (major, minor, patch)"
            exit 1
        fi

        NEW_VERSION=$(bump_version "$BUMP_TYPE")
        echo "Bumping $BUMP_TYPE version: $(get_current_version) -> $NEW_VERSION"

        if [ "$DRY_RUN" = "false" ]; then
            set_version "$NEW_VERSION"
            create_changelog_entry "$NEW_VERSION"
            echo "✓ Version bumped to $NEW_VERSION"
        fi
        ;;

    tag)
        VERSION=$1
        if [ -z "$VERSION" ]; then
            echo "ERROR: Specify version to tag"
            exit 1
        fi

        echo "Tagging current state as version $VERSION"
        if [ "$DRY_RUN" = "false" ]; then
            set_version "$VERSION"
            build_and_tag "$VERSION"
            echo "✓ Tagged version $VERSION"
        fi
        ;;

    push)
        VERSION=${1:-$(get_current_version)}
        echo "Pushing version $VERSION to registry"

        if [ "$DRY_RUN" = "false" ]; then
            push_to_registry "$VERSION"
            echo "✓ Pushed version $VERSION"
        fi
        ;;

    pull)
        VERSION=${1:-$(get_current_version)}
        if [ -z "$REGISTRY" ]; then
            echo "ERROR: No registry specified"
            exit 1
        fi

        echo "Pulling version $VERSION from registry"
        if [ "$DRY_RUN" = "false" ]; then
            docker pull "$REGISTRY/$IMAGE_NAME:$VERSION"
            docker tag "$REGISTRY/$IMAGE_NAME:$VERSION" "$IMAGE_NAME:$VERSION"
            echo "✓ Pulled version $VERSION"
        fi
        ;;

    cleanup)
        echo "Cleaning up old Docker images"
        if [ "$DRY_RUN" = "false" ]; then
            cleanup_old_images
            echo "✓ Cleanup completed"
        fi
        ;;

    rollback)
        VERSION=$1
        if [ -z "$VERSION" ]; then
            echo "ERROR: Specify version to rollback to"
            exit 1
        fi

        echo "Rolling back to version $VERSION"
        if [ "$DRY_RUN" = "false" ]; then
            rollback_version "$VERSION"
            echo "✓ Rolled back to version $VERSION"
        fi
        ;;

    release)
        VERSION=$1
        if [ -z "$VERSION" ]; then
            echo "ERROR: Specify version for release"
            exit 1
        fi

        echo "Creating full release for version $VERSION"
        if [ "$DRY_RUN" = "false" ]; then
            set_version "$VERSION"
            create_changelog_entry "$VERSION"
            build_and_tag "$VERSION"

            if [ -n "$REGISTRY" ]; then
                push_to_registry "$VERSION"
            fi

            echo "✅ Release $VERSION completed!"
        fi
        ;;

    *)
        echo "ERROR: Unknown command: $COMMAND"
        echo ""
        show_help
        exit 1
        ;;
esac
import { ChangeDetectionStrategy, Component, DestroyRef, OnInit, computed, effect, inject, signal, viewChild } from '@angular/core';
import { BreakpointObserver } from '@angular/cdk/layout';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { ActivatedRoute, Router, RouterLink } from '@angular/router';
import { firstValueFrom, map } from 'rxjs';
import { ComposerValue, PostComposerComponent } from '../network/post-composer.component';
import { PostActions, PostCardsComponent, PostGroup } from '../network/post-cards.component';
import { MorePostsComponent } from '../network/more-posts.component';
import { PostPager } from '../network/post-pager';
import { HttpClient } from '@angular/common/http';
import { environment } from '@env/environment';
import { MatIconModule } from '@angular/material/icon';
import { MatButtonModule } from '@angular/material/button';
import { MatMenuModule } from '@angular/material/menu';
import { AuthService } from '@core/auth/auth.service';
import { GroupsService } from '@core/services/groups.service';
import { NetworkService } from '@core/services/network.service';
import { NotificationService } from '@core/services/notification.service';
import { Group, GroupMember } from '@core/models/groups.models';
import { DirectoryPerson, FeedItem } from '@core/models/network.models';
import { asCard } from './group-post-card';
import { POST_VIEWS } from '@core/product/network-only';
import { TellAFriendService } from '@core/services/tell-a-friend.service';
import { publicOrigin } from '@core/platform/platform';

type Section = 'feed' | 'members';
type FeedView = 'all' | 'saved';

@Component({
  selector: 'app-group-detail',
  standalone: true,
  changeDetection: ChangeDetectionStrategy.OnPush,
  imports: [RouterLink, MatIconModule, MatButtonModule, MatMenuModule, PostComposerComponent, PostCardsComponent, MorePostsComponent],
  templateUrl: './group-detail.component.html',
  // "Start a post", the editor and the phone sheet are the home feed's; the posts are its card (post-cards.component).
  styleUrls: ['../network/feed.component.scss'],
  styles: [`
    .vs-group-av { width: 56px; height: 56px; border-radius: 9999px; flex-shrink: 0; font-size: 1.1rem; }
    .vs-group-name { font-size: 1.125rem; line-height: 1.3; font-weight: 700; color: rgb(var(--vs-content)); overflow-wrap: anywhere; }
    .vs-row-av { width: 2.25rem; height: 2.25rem; font-size: 0.75rem; }
    .vs-group-feed { max-width: 680px; margin-inline: auto; }
    .vs-row-name { display: block; font-size: 0.875rem; font-weight: 600; color: rgb(var(--vs-content)); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
    @media (min-width: 768px) {
      .vs-group-av { width: 64px; height: 64px; font-size: 1.25rem; }
      .vs-group-name { font-size: 1.25rem; }
    }
  `],
})
export class GroupDetailComponent implements OnInit {
  protected readonly postViews = POST_VIEWS;
  private readonly route = inject(ActivatedRoute);
  private readonly router = inject(Router);
  private readonly groups = inject(GroupsService);
  private readonly net = inject(NetworkService);
  private readonly notify = inject(NotificationService);
  private readonly auth = inject(AuthService);
  private readonly http = inject(HttpClient);

  private groupId = '';
  protected readonly group = signal<Group | null>(null);
  protected readonly members = signal<GroupMember[]>([]);
  protected readonly requests = signal<GroupMember[]>([]);
  /** Which of the group's posts: all of them, or the ones this member saved. */
  protected readonly view = signal<FeedView>('all');
  /** The group's posts, in the shape the post card reads (see `asCard`); more load as the member scrolls. */
  protected readonly pager = new PostPager<FeedItem>(async (page, size) =>
    (await firstValueFrom(this.groups.posts(this.groupId, page, size, this.view() === 'saved'))).map(asCard));
  protected readonly posts = this.pager.posts;
  protected readonly loading = signal(true);
  protected readonly section = signal<Section>('feed');
  protected readonly posting = signal(false);

  // Invite-from-directory panel (managers).
  protected readonly showInvite = signal(false);
  protected readonly directory = signal<DirectoryPerson[]>([]);
  protected readonly invitedIds = signal<Set<string>>(new Set());
  protected readonly invitable = computed(() => {
    const members = new Set(this.members().map((m) => m.user_id));
    return this.directory().filter((p) => !members.has(p.user_id));
  });

  protected readonly isMember = computed(() => this.group()?.my_status === 'active');
  protected readonly isManager = computed(() => {
    const role = this.group()?.my_role;
    return role === 'owner' || role === 'admin';
  });
  protected readonly isOwner = computed(() => this.group()?.my_role === 'owner');
  protected readonly inviteLink = signal<{ code: string; url: string } | null>(null);

  protected async loadInviteLink(reset: boolean): Promise<void> {
    const g = this.group();
    if (!g || (reset && !window.confirm('Make a new link? The old one will stop working.'))) return;
    try {
      this.inviteLink.set(await firstValueFrom(this.http.post<{ code: string; url: string }>(
        `${environment.apiBaseUrl}/groups/${g.id}/invite-link${reset ? '?reset=true' : ''}`, {})));
      if (reset) this.notify.success('New invite link ready; the old one no longer works.');
    } catch { /* toast shown */ }
  }

  protected async copyInviteLink(url: string): Promise<void> {
    try { await navigator.clipboard.writeText(url); this.notify.success('Invite link copied.'); } catch { /* clipboard unavailable */ }
  }
  protected readonly myId = computed(() => this.auth.user()?.id ?? '');
  protected readonly myName = computed(() => this.auth.user()?.full_name ?? '');
  protected readonly myPhoto = computed(() => this.auth.user()?.avatar_url ?? null);

  // Phones: the composer is a one-line prompt that opens a full-screen sheet, as on the main feed.
  protected readonly compact = signal(false);
  protected readonly composerOpen = signal(false);
  private readonly sheetOpen = computed(() => this.compact() && this.composerOpen() && this.section() === 'feed');
  private readonly sheetClass = effect(() => document.body.classList.toggle('vs-sheet-open', this.sheetOpen()));
  private readonly clearSheetClass = inject(DestroyRef).onDestroy(() => document.body.classList.remove('vs-sheet-open'));
  private readonly tellAFriend = inject(TellAFriendService);

  constructor() {
    inject(BreakpointObserver).observe('(max-width: 767px)').pipe(takeUntilDestroyed())
      .subscribe(({ matches }) => this.compact.set(matches));
  }

  protected openComposer(): void {
    this.composerOpen.set(true);
    setTimeout(() => this.composer()?.focus(), 50);
  }

  protected quickPhotos(input: HTMLInputElement): void {
    const files = Array.from(input.files ?? []);
    input.value = '';
    if (!files.length) return;
    this.openComposer();
    setTimeout(() => this.composer()?.addFiles(files), 80);
  }

  /** What the post card needs to know about the place: a repost stays in the group, managers can delete. */
  protected readonly cardGroup = computed<PostGroup>(() => ({ name: this.group()?.name ?? 'the group', moderator: this.isManager() }));

  /** The post card's actions, sent to the group's endpoints. */
  protected readonly postActions: PostActions = {
    react: (post, kind) => this.groups.reactPost(post.id, kind),
    unreact: (post) => this.groups.unreactPost(post.id),
    repost: (post, thoughts) => this.groups.sharePost(post.id, thoughts).pipe(map(asCard)),
    bookmark: (post, on) => (on ? this.groups.bookmarkPost(post.id) : this.groups.unbookmarkPost(post.id)),
    comments: (post) => this.groups.comments(post.id),
    addComment: (post, body) => this.groups.addComment(post.id, body),
    deleteComment: (comment) => this.groups.deleteComment(comment.id),
    deletePost: (post) => this.groups.deletePost(post.id),
    report: (post, category, reason) => this.groups.reportPost(post.id, category, reason),
    /** The phone's share sheet (any app): an excerpt and the group's address. */
    sendOut: (post) => {
      const name = this.group()?.name ?? 'a group';
      const excerpt = (post.content || '').replace(/\s+/g, ' ').trim();
      const short = excerpt.length > 220 ? `${excerpt.slice(0, 220).replace(/\s+\S*$/, '')}…` : excerpt;
      return this.tellAFriend.shareLink(`${post.author_name} in ${name}`,
        `${post.author_name} in ${name} on VidhiSangh: "${short}"`, this.groupUrl());
    },
  };

  protected onPostRemoved(): void {
    this.patchGroup({ post_count: Math.max(0, (this.group()?.post_count ?? 1) - 1) });
  }

  /** A repost is a new post in this group: at the top of its feed (not among the saved ones). */
  protected onReposted(repost: FeedItem): void {
    if (this.view() === 'all') this.posts.update((list) => [repost, ...list]);
    this.patchGroup({ post_count: (this.group()?.post_count ?? 0) + 1 });
  }

  /** Taken out of the saved ones while looking at them. */
  protected onUnsaved(post: FeedItem): void {
    if (this.view() === 'saved') this.posts.update((list) => list.filter((p) => p.id !== post.id));
  }

  protected async switchView(view: FeedView): Promise<void> {
    if (this.view() === view) return;
    this.view.set(view);
    await this.pager.load(true);
  }

  private groupUrl(): string {
    return `${publicOrigin()}/app/groups/${this.groupId}`;
  }

  protected shareGroup(): Promise<void> {
    const g = this.group();
    return this.tellAFriend.shareLink(g?.name ?? 'VidhiSangh', `${g?.name} on VidhiSangh${g?.description ? `: ${g.description}` : ''}`, this.groupUrl());
  }

  protected shareInviteLink(url: string): Promise<void> {
    const g = this.group();
    return this.tellAFriend.shareLink(`Join ${g?.name}`, `Join ${g?.name} on VidhiSangh:`, url, 'Invite people');
  }
  protected readonly myInitials = computed(() => this.initials(this.auth.user()?.full_name ?? ''));

  async ngOnInit(): Promise<void> {
    this.groupId = this.route.snapshot.paramMap.get('id') ?? '';
    await this.load();
  }

  private async load(): Promise<void> {
    this.loading.set(true);
    try {
      const group = await firstValueFrom(this.groups.get(this.groupId));
      this.group.set(group);
      await this.refreshMemberViews();
      if (group.my_status === 'active') await this.pager.load();
    } catch {
      /* handled */
    } finally {
      this.loading.set(false);
    }
  }

  private async refreshMemberViews(): Promise<void> {
    if (!this.isMember()) return;
    this.members.set(await firstValueFrom(this.groups.members(this.groupId)));
    if (this.isManager()) {
      this.requests.set(await firstValueFrom(this.groups.requests(this.groupId)));
    }
  }

  protected initials(name: string): string {
    return name.split(' ').map((p) => p[0]).slice(0, 2).join('').toUpperCase() || '?';
  }

  // ── Membership ─────────────────────────────────────────────────
  protected async join(): Promise<void> {
    const group = this.group();
    if (!group) return;
    try {
      const m = await firstValueFrom(this.groups.join(group.id));
      this.notify.success(
        m.status === 'active' ? `You joined ${group.name}.` : 'Request sent for approval.',
      );
      await this.load();
    } catch {
      /* handled */
    }
  }

  protected async leave(): Promise<void> {
    const group = this.group();
    if (!group) return;
    try {
      await firstValueFrom(this.groups.leave(group.id));
      this.notify.info(`You left ${group.name}.`);
      await this.load();
    } catch {
      /* handled */
    }
  }

  protected async deleteGroup(): Promise<void> {
    const group = this.group();
    if (!group) return;
    try {
      await firstValueFrom(this.groups.remove(group.id));
      this.notify.success(`${group.name} deleted.`);
      await this.router.navigate(['/app/groups']);
    } catch {
      /* handled */
    }
  }

  // ── Moderation ─────────────────────────────────────────────────
  protected async approve(m: GroupMember): Promise<void> {
    try {
      await firstValueFrom(this.groups.approve(this.groupId, m.user_id));
      this.notify.success(`${m.member_name} approved.`);
      await this.load();
    } catch {
      /* handled */
    }
  }

  protected async reject(m: GroupMember): Promise<void> {
    try {
      await firstValueFrom(this.groups.reject(this.groupId, m.user_id));
      this.requests.update((list) => list.filter((r) => r.user_id !== m.user_id));
    } catch {
      /* handled */
    }
  }

  protected async promote(m: GroupMember): Promise<void> {
    await this.changeRole(m, m.role === 'admin' ? 'member' : 'admin');
  }

  private async changeRole(m: GroupMember, role: 'admin' | 'member'): Promise<void> {
    try {
      const updated = await firstValueFrom(this.groups.setRole(this.groupId, m.user_id, role));
      this.members.update((list) => list.map((x) => (x.user_id === m.user_id ? updated : x)));
      this.notify.success(`${m.member_name} is now ${role}.`);
    } catch {
      /* handled */
    }
  }

  protected async removeMember(m: GroupMember): Promise<void> {
    try {
      await firstValueFrom(this.groups.removeMember(this.groupId, m.user_id));
      this.members.update((list) => list.filter((x) => x.user_id !== m.user_id));
      this.patchGroup({ member_count: Math.max(0, (this.group()?.member_count ?? 1) - 1) });
    } catch {
      /* handled */
    }
  }

  // ── Inviting people ────────────────────────────────────────────
  protected async toggleInvitePanel(): Promise<void> {
    const next = !this.showInvite();
    this.showInvite.set(next);
    if (next && this.directory().length === 0) {
      try {
        this.directory.set(await firstValueFrom(this.net.directory()));
      } catch {
        /* handled */
      }
    }
  }

  protected async invitePerson(person: DirectoryPerson): Promise<void> {
    try {
      await firstValueFrom(this.groups.invite(this.groupId, person.user_id));
      this.invitedIds.update((set) => new Set(set).add(person.user_id));
      this.notify.success(`Invitation sent to ${person.display_name}.`);
    } catch {
      /* handled */
    }
  }

  protected isInvited(userId: string): boolean {
    return this.invitedIds().has(userId);
  }

  // ── Community feed ─────────────────────────────────────────────
  /** The formatting composer's current value (text, cleaned HTML, uploaded photos). */
  protected readonly composed = signal<ComposerValue>({ html: '', text: '', imageIds: [], uploading: false });
  private readonly composer = viewChild(PostComposerComponent);
  protected readonly canPost = computed(() => {
    const c = this.composed();
    return !c.uploading && (!!c.text.trim() || c.imageIds.length > 0);
  });

  protected async publish(): Promise<void> {
    const c = this.composed();
    if (!this.canPost() || this.posting()) return;
    this.posting.set(true);
    try {
      const post = await firstValueFrom(this.groups.createPost(this.groupId, {
        content: c.text.trim(), content_html: c.html || null, image_ids: c.imageIds,
      }));
      if (this.view() === 'all') this.posts.update((list) => [asCard(post), ...list]);
      else await this.switchView('all');   // the new post is among all posts, not the saved ones
      this.patchGroup({ post_count: (this.group()?.post_count ?? 0) + 1 });
      this.composer()?.clear();
      // Back to the one-line prompt, with the new post right below it.
      this.composerOpen.set(false);
    } catch {
      /* handled */
    } finally {
      this.posting.set(false);
    }
  }

  private patchGroup(changes: Partial<Group>): void {
    this.group.update((g) => (g ? { ...g, ...changes } : g));
  }
}

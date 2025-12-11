//@flow
import React, { PureComponent } from 'react';
import { T } from 'lib/lioness';
import sortBy from 'lodash/sortBy';
import map from 'lodash/map';
import type { SemanticShorthandContent } from 'semantic-ui-react';
import { Table } from 'semantic-ui-react';
import { TaskStatus } from 'modules/tasks/typedefs';
import TasksTableRow from './TasksTableRow';
import moment from 'moment';
import { USER_TASK_STATES } from 'lib/constants';
import TaskArtifactModal from '../TaskArtifactModal';

type Props = {
  userTasks: TaskStatus[],
  mutateUserTasks: () => void,
  // eslint-disable-next-line
  // flowtype/space-after-type-colon
  activeFilter:
    | 'all'
    | USER_TASK_STATES.in_progress
    | USER_TASK_STATES.succeeded
    | USER_TASK_STATES.failed
    | USER_TASK_STATES.pending
    | USER_TASK_STATES.canceled
    | USER_TASK_STATES.retrying,
  onTaskSucceeded: () => void,
  onTaskCanceled: () => void,
  tokenDecoded: *,
  tz?: string,
};

type State = {
  data: TaskStatus[],
  originalData: TaskStatus[],
  direction: 'ascending' | 'descending',
  // eslint-disable-next-line
  // flowtype/space-after-type-colon
  activeFilter:
    | 'all'
    | USER_TASK_STATES.in_progress
    | USER_TASK_STATES.succeeded
    | USER_TASK_STATES.failed
    | USER_TASK_STATES.pending
    | USER_TASK_STATES.canceled
    | USER_TASK_STATES.retrying,
  column?: string,
  artifactsViewerOpen: boolean,
  artifactsViewerTask: TaskStatus,
};

class TasksList extends PureComponent<Props, State> {
  constructor(props: Props) {
    super(props);

    this.state = {
      originalData: props.userTasks,
      activeFilter: props.activeFilter,
      data: this.handleFilter(props.userTasks, props.activeFilter),
      column: 'created-at',
      direction: 'descending',
    };
  }
  componentDidMount() {
    // For created-at column, descending is the right way
    this.handleSort(this.state.column, true, true, true)();
  }

  componentDidUpdate(prevProps: Props) {
    if (this.props.userTasks.length !== prevProps.userTasks.length) {
      this.setState({
        data: this.handleFilter(this.props.userTasks, this.state.activeFilter),
        originalData: this.props.userTasks,
      });
    }
    if (this.props.activeFilter !== prevProps.activeFilter) {
      this.setState({
        data: this.handleFilter(this.state.originalData, this.props.activeFilter),
        activeFilter: this.props.activeFilter,
      });
    }
  }

  handleSort =
    (clickedColumn: string, sortable = true, force = false, forceDescending = false) =>
    () => {
      const { column, data, direction, originalData } = this.state;

      if ((column !== clickedColumn && sortable) || force) {
        this.setState({
          ...(clickedColumn !== column
            ? {
                column: clickedColumn,
              }
            : {}),
          data: forceDescending
            ? this.sortDataBy(data, clickedColumn).reverse()
            : this.sortDataBy(data, clickedColumn),
          originalData: forceDescending
            ? this.sortDataBy(originalData, clickedColumn).reverse()
            : this.sortDataBy(originalData, clickedColumn),
          direction: forceDescending ? 'descending' : 'ascending',
        });

        return;
      }

      if (sortable) {
        this.setState({
          data: data.reverse(),
          originalData: originalData.reverse(),
          direction: direction === 'ascending' ? 'descending' : 'ascending',
        });
      }
    };

  sortDataBy(data, column) {
    let returnData;
    if (column !== 'created-at') {
      returnData = sortBy(data, [column]);
    } else {
      returnData = sortBy(data, [(o) => this.parseDate(o.created)]);
    }

    return returnData;
  }

  handleFilter(originalData, filterName) {
    if (filterName === 'all') return originalData;
    let returnData;
    returnData = originalData.filter((o) => o.state === filterName);
    return returnData;
  }

  parseDate(dateString, dateStringFormat = 'YYYY-MM-DDTHH:mm:ss.SZ') {
    const momentDate = moment(dateString, dateStringFormat);
    return momentDate.toDate();
  }

  getHeaderCell = (
    label: SemanticShorthandContent,
    fieldName: string,
    column?: string,
    direction: 'ascending' | 'descending',
    width?: number,
    sortable = true
  ) => {
    return width ? (
      <Table.HeaderCell
        sorted={column === fieldName && sortable ? direction : null}
        onClick={this.handleSort(fieldName, sortable)}
        width={width}
      >
        {label}
      </Table.HeaderCell>
    ) : (
      <Table.HeaderCell
        sorted={column === fieldName && sortable ? direction : null}
        onClick={this.handleSort(fieldName, sortable)}
      >
        {label}
      </Table.HeaderCell>
    );
  };

  activateArtifactsViewer = (task) => () => {
    this.setState({
      artifactsViewerOpen: true,
      artifactsViewerTask: task,
    });
  };

  render() {
    const { column, data, direction } = this.state;

    return (
      <>
        <Table sortable selectable fixed>
          <Table.Header>
            <Table.Row>
              {this.getHeaderCell(<T>Task ID</T>, 'taskId', column, direction, 1)}
              {this.getHeaderCell(<T>Task Name</T>, 'name', column, direction, 2)}
              {this.getHeaderCell(<T>Created At</T>, 'created-at', column, direction, 1)}
              {this.props.tokenDecoded.isSuperuser &&
                this.getHeaderCell(<T>Owner</T>, 'owner', column, direction, 1)}
              {this.getHeaderCell(<T>State</T>, 'state', column, direction, 1)}
              {this.getHeaderCell(<T>Progress</T>, 'completedSteps', column, direction, 3)}
              {this.getHeaderCell(<T>Actions</T>, 'actions', column, direction, 1, false)}
            </Table.Row>
          </Table.Header>
          <Table.Body>
            {map(data, (task) => {
              const {
                taskId,
                name,
                state,
                completedSteps,
                totalSteps,
                created,
                organizationName,
                taskClass,
                artifacts,
              } = task;
              return (
                <Table.Row
                  key={taskId}
                  style={{ cursor: 'pointer' }}
                  onClick={this.activateArtifactsViewer(task)}
                >
                  <TasksTableRow
                    key={taskId}
                    taskId={taskId}
                    name={name}
                    state={state}
                    organizationName={organizationName}
                    taskClass={taskClass}
                    initialTaskProgress={(completedSteps / totalSteps) * 100}
                    createdAtDate={this.parseDate(created)}
                    mutateUserTasks={this.props.mutateUserTasks}
                    activateArtifactsViewer={this.activateArtifactsViewer(task)}
                    artifacts={artifacts}
                    taskPollingInterval={
                      (this.props.userTasks.filter((o) => o.state === USER_TASK_STATES.in_progress)
                        .length /
                        2) *
                      1000
                    }
                    onTaskSucceeded={this.props.onTaskSucceeded}
                    onTaskCanceled={this.props.onTaskCanceled}
                    tokenDecoded={this.props.tokenDecoded}
                    tz={this.props.tz}
                  />
                </Table.Row>
              );
            })}
          </Table.Body>
        </Table>
        <TaskArtifactModal
          open={this.state.artifactsViewerOpen}
          taskStatus={this.state.artifactsViewerTask}
          onClose={() => this.setState({ artifactsViewerOpen: false })}
          mutateUserTasks={this.props.mutateUserTasks}
        />
      </>
    );
  }
}

export default TasksList;
